"""
Lexical matching utilities for hybrid (vector + keyword) search.

Helps catch structural cues that pure vector similarity might miss:
- Names, abbreviations (AI ↔ artificial intelligence)
- Synonyms and related terms
- Exact keyword matches
"""
import re
import logging
from typing import Tuple, Set, Dict, List

# Load abbreviation mappings once at module import
try:
    from app.data.abbreviations import ABBREVIATION_MAP, REVERSE_ABBREVIATION_MAP
    ABBREVIATIONS_LOADED = True
except ImportError:
    # Fallback if abbreviations file doesn't exist
    ABBREVIATION_MAP = {}
    REVERSE_ABBREVIATION_MAP = {}
    ABBREVIATIONS_LOADED = False

logger = logging.getLogger(__name__)


class LexicalMatcher:
    """Lexical matching for hybrid search"""
    
    # Class-level cache for loaded abbreviations (loaded once)
    _abbreviation_map: Dict[str, List[str]] = ABBREVIATION_MAP if ABBREVIATIONS_LOADED else {}
    _reverse_map: Dict[str, List[str]] = REVERSE_ABBREVIATION_MAP if ABBREVIATIONS_LOADED else {}

    @staticmethod
    def normalize_text(text: str) -> str:
        """Normalize text for comparison"""
        # Lowercase and remove punctuation
        text = text.lower()
        text = re.sub(r'[^\w\s]', ' ', text)
        return text

    @staticmethod
    def extract_keywords(text: str, min_length: int = 2) -> Set[str]:
        """Extract keywords from text"""
        normalized = LexicalMatcher.normalize_text(text)
        # Split and filter short words
        words = [w for w in normalized.split() if len(w) >= min_length]
        return set(words)

    @staticmethod
    def jaccard_similarity(set1: Set[str], set2: Set[str]) -> float:
        """Calculate Jaccard similarity between two sets"""
        if not set1 or not set2:
            return 0.0
        intersection = len(set1 & set2)
        union = len(set1 | set2)
        return intersection / union if union > 0 else 0.0

    @staticmethod
    def calculate_lexical_similarity(query: str, candidate: str, enable_abbreviation: bool = True) -> Tuple[float, float]:
        """
        Calculate lexical similarity between query and candidate.
        
        Returns:
            Tuple of (keyword_overlap_score, abbreviation_match_score)
            - keyword_overlap: Jaccard similarity of keywords
            - abbreviation_match: Bonus for abbreviation matches (AI ↔ artificial intelligence)
        """
        query_keywords = LexicalMatcher.extract_keywords(query)
        candidate_keywords = LexicalMatcher.extract_keywords(candidate)
        
        # Jaccard similarity for keyword overlap
        keyword_overlap = LexicalMatcher.jaccard_similarity(query_keywords, candidate_keywords)
        
        # Abbreviation matching using comprehensive mapping
        # Dictionary lookup is O(1) per abbreviation - very fast even with 100+ entries
        abbreviation_bonus = 0.0
        if enable_abbreviation and keyword_overlap > 0 and LexicalMatcher._abbreviation_map:
            query_lower = query.lower()
            candidate_lower = candidate.lower()
            
            # Fast dictionary lookup for abbreviations (O(1) per lookup)
            for abbrev, full_terms in LexicalMatcher._abbreviation_map.items():
                abbrev_pattern = r'\b' + re.escape(abbrev) + r'\b'
                
                # Check if query has abbreviation and candidate has full terms
                if re.search(abbrev_pattern, query_lower):
                    if all(term in candidate_lower for term in full_terms):
                        abbreviation_bonus = 0.3
                        break  # Found a match, no need to continue
                
                # Check if candidate has abbreviation and query has full terms
                elif re.search(abbrev_pattern, candidate_lower):
                    if all(term in query_lower for term in full_terms):
                        abbreviation_bonus = 0.3
                        break  # Found a match, no need to continue
        
        return keyword_overlap, abbreviation_bonus

    @staticmethod
    def hybrid_score(
        vector_score: float,
        lexical_score: float,
        abbreviation_bonus: float = 0.0,
        vector_weight: float = 0.7,
        lexical_weight: float = 0.3
    ) -> float:
        """
        Combine vector and lexical scores into hybrid score.
        
        Args:
            vector_score: Vector similarity score (0-1)
            lexical_score: Lexical similarity score (0-1)
            abbreviation_bonus: Bonus for abbreviation matches (0-1)
            vector_weight: Weight for vector score
            lexical_weight: Weight for lexical score
        
        Returns:
            Hybrid score (0-1)
        """
        # Normalize weights
        total_weight = vector_weight + lexical_weight
        vector_weight = vector_weight / total_weight
        lexical_weight = lexical_weight / total_weight
        
        # Calculate weighted average
        hybrid = (vector_weight * vector_score) + (lexical_weight * lexical_score)
        
        # Add abbreviation bonus (capped at 1.0)
        hybrid = min(1.0, hybrid + abbreviation_bonus)
        
        return hybrid

