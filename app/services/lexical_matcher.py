"""
Lexical matching utilities for hybrid search.

Catches structural cues that pure vector similarity might miss:
- Keyword overlap (Jaccard similarity)
- Abbreviation matching (AI ↔ artificial intelligence)
- Question type detection (prevents false matches between who/what/when/etc.)
"""
import re
from typing import Tuple, Set, Dict, List, Optional

# Load abbreviation mappings
try:
    from app.data.abbreviations import ABBREVIATION_MAP
    ABBREVIATIONS_LOADED = True
except ImportError:
    ABBREVIATION_MAP = {}
    ABBREVIATIONS_LOADED = False

# Question words that indicate different question types
QUESTION_WORDS = {'who', 'what', 'when', 'where', 'why', 'how', 'which', 'whom'}


class LexicalMatcher:
    """Lexical matching utilities for hybrid search."""

    _abbreviation_map: Dict[str, List[str]] = ABBREVIATION_MAP if ABBREVIATIONS_LOADED else {}

    @staticmethod
    def expand_abbreviations(text: str) -> str:
        """
        Expand known abbreviations in text for better embedding similarity.

        Example: "What is ML?" -> "What is ML (machine learning)?"
        """
        if not LexicalMatcher._abbreviation_map:
            return text

        result = text
        text_lower = text.lower()

        for abbrev, full_terms in LexicalMatcher._abbreviation_map.items():
            # Match abbreviation as whole word (case-insensitive)
            pattern = r'\b' + re.escape(abbrev) + r'\b'
            if re.search(pattern, text_lower):
                # Find the actual match position in original text (preserving case)
                match = re.search(pattern, text_lower)
                if match:
                    # Get the original case version
                    start, end = match.start(), match.end()
                    original_abbrev = text[start:end]
                    # Expand: "ML" -> "ML (machine learning)"
                    expansion = f"{original_abbrev} ({' '.join(full_terms)})"
                    result = result[:start] + expansion + result[end:]
                    break  # Only expand first abbreviation found

        return result

    @staticmethod
    def normalize_text(text: str) -> str:
        """Normalize text for comparison."""
        text = text.lower()
        text = re.sub(r'[^\w\s]', ' ', text)
        return text

    @staticmethod
    def extract_keywords(text: str, min_length: int = 2) -> Set[str]:
        """Extract keywords from text."""
        normalized = LexicalMatcher.normalize_text(text)
        return {w for w in normalized.split() if len(w) >= min_length}

    @staticmethod
    def jaccard_similarity(set1: Set[str], set2: Set[str]) -> float:
        """Calculate Jaccard similarity between two sets."""
        if not set1 or not set2:
            return 0.0
        intersection = len(set1 & set2)
        union = len(set1 | set2)
        return intersection / union if union > 0 else 0.0

    @staticmethod
    def get_query_intent(text: str) -> str:
        """
        Determine the intent/type of the query.

        Returns a normalized intent category:
        - 'definition': what is, define, tell me about, explain
        - 'who': who
        - 'when': when
        - 'where': where
        - 'reason': why
        - 'method': how
        - 'other': everything else
        """
        text_lower = text.lower().strip()

        # Check for definition-style queries
        definition_patterns = [
            r'^what\s+is\b', r'^what\s+are\b', r"^what's\b",
            r'^what\s+causes\b', r'^what\s+does\b',
            r'^define\b', r'^explain\b', r'^describe\b',
            r'^tell\s+me\s+about\b', r'^tell\s+me\s+what\b',
        ]
        for pattern in definition_patterns:
            if re.search(pattern, text_lower):
                return 'definition'

        # Check for specific question words
        words = text_lower.split()
        for word in words[:3]:
            clean = re.sub(r'[^a-z]', '', word)
            if clean == 'who' or clean == 'whom':
                return 'who'
            if clean == 'when':
                return 'when'
            if clean == 'where':
                return 'where'
            if clean == 'why':
                return 'reason'
            if clean == 'how':
                return 'method'

        return 'other'

    @staticmethod
    def questions_compatible(query: str, candidate: str) -> bool:
        """
        Check if two queries have compatible intents.

        Returns False if they're asking fundamentally different things.
        """
        q1_intent = LexicalMatcher.get_query_intent(query)
        q2_intent = LexicalMatcher.get_query_intent(candidate)

        # Same intent is compatible
        if q1_intent == q2_intent:
            return True

        # 'other' is compatible with anything (allows flexible matching)
        if q1_intent == 'other' or q2_intent == 'other':
            return True

        # Definition-style queries are compatible with method queries sometimes
        # e.g., "What is the recipe for pizza?" vs "How do I make pizza?"
        # But we'll keep them separate as they often expect different answers

        # Different specific intents are incompatible
        return False

    @staticmethod
    def calculate_lexical_similarity(
        query: str,
        candidate: str,
        enable_abbreviation: bool = True
    ) -> Tuple[float, float, bool]:
        """
        Calculate lexical similarity between query and candidate.

        Returns:
            (keyword_overlap, abbreviation_bonus, questions_compatible)
        """
        # Check question type compatibility first
        compatible = LexicalMatcher.questions_compatible(query, candidate)

        query_keywords = LexicalMatcher.extract_keywords(query)
        candidate_keywords = LexicalMatcher.extract_keywords(candidate)

        keyword_overlap = LexicalMatcher.jaccard_similarity(query_keywords, candidate_keywords)

        abbreviation_bonus = 0.0
        if enable_abbreviation and LexicalMatcher._abbreviation_map:
            query_lower = query.lower()
            candidate_lower = candidate.lower()

            for abbrev, full_terms in LexicalMatcher._abbreviation_map.items():
                abbrev_pattern = r'\b' + re.escape(abbrev) + r'\b'

                if re.search(abbrev_pattern, query_lower):
                    if all(term in candidate_lower for term in full_terms):
                        abbreviation_bonus = 0.3
                        break
                elif re.search(abbrev_pattern, candidate_lower):
                    if all(term in query_lower for term in full_terms):
                        abbreviation_bonus = 0.3
                        break

        return keyword_overlap, abbreviation_bonus, compatible

    @staticmethod
    def hybrid_score(
        vector_score: float,
        lexical_score: float,
        abbreviation_bonus: float = 0.0,
        vector_weight: float = 0.7,
        lexical_weight: float = 0.15
    ) -> float:
        """
        Boost vector score with lexical matching.

        Returns vector_score + lexical boost (additive, not averaging).
        """
        hybrid = vector_score + (lexical_weight * lexical_score) + abbreviation_bonus
        return min(1.0, hybrid)
