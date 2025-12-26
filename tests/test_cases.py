"""
Semantic Cache Benchmark Test Cases

Categories:
1. Exact duplicates (should always hit cache)
2. Semantic paraphrases (should hit cache with good similarity)
3. Related but different (should NOT hit cache)
4. Completely unrelated (should NOT hit cache)
5. Time-sensitive queries (should have short TTL)
6. Edge cases (special chars, long queries, etc.)
"""

# Each test case: (original_query, variant_query, expected_cache_hit, category)
# expected_cache_hit: True = should hit, False = should miss, None = uncertain

TEST_CASES = [
    # === 1. EXACT DUPLICATES (100% should hit) ===
    (
        "What is the capital of France?",
        "What is the capital of France?",
        True,
        "exact_duplicate"
    ),
    (
        "How does machine learning work?",
        "How does machine learning work?",
        True,
        "exact_duplicate"
    ),

    # === 2. SEMANTIC PARAPHRASES (should hit with hybrid matching) ===
    (
        "What is the capital of France?",
        "Tell me the capital of France",
        True,
        "paraphrase"
    ),
    (
        "What is the capital of France?",
        "Which city is France's capital?",
        True,
        "paraphrase"
    ),
    (
        "Who invented the telephone?",
        "Who was the telephone invented by?",
        True,
        "paraphrase"
    ),
    (
        "Who invented the telephone?",
        "Who created the telephone?",
        True,
        "paraphrase"
    ),
    (
        "What is artificial intelligence?",
        "What is AI?",
        True,
        "paraphrase_abbreviation"
    ),
    (
        "What is machine learning?",
        "What is ML?",
        True,
        "paraphrase_abbreviation"
    ),
    (
        "What are the benefits of exercise?",
        "What are the advantages of working out?",
        None,  # Low vector similarity - different word choices
        "paraphrase"
    ),
    (
        "What are the benefits of exercise?",
        "Why is exercise good for you?",
        None,  # Different question intent (what vs why), uncertain match
        "paraphrase"
    ),
    (
        "How do I make a pizza?",
        "What's the recipe for pizza?",
        None,  # Different question intent (how vs what), but semantically similar
        "paraphrase"
    ),
    (
        "What is Python programming language?",
        "Tell me about Python programming",
        True,
        "paraphrase"
    ),
    (
        "What causes global warming?",
        "What are the causes of climate change?",
        None,  # Different terminology (global warming vs climate change)
        "paraphrase"
    ),

    # === 3. RELATED BUT DIFFERENT (should NOT hit cache) ===
    (
        "What is the capital of France?",
        "What is the population of France?",
        False,
        "related_different"
    ),
    (
        "Who invented the telephone?",
        "When was the telephone invented?",
        False,
        "related_different"
    ),
    (
        "What is machine learning?",
        "What are the types of machine learning?",
        False,
        "related_different"
    ),
    (
        "How does photosynthesis work?",
        "What is chlorophyll?",
        False,
        "related_different"
    ),
    (
        "What is Python?",
        "What is JavaScript?",
        False,
        "related_different"
    ),

    # === 4. COMPLETELY UNRELATED (should NOT hit cache) ===
    (
        "What is the capital of France?",
        "How do I bake a chocolate cake?",
        False,
        "unrelated"
    ),
    (
        "Who invented the telephone?",
        "What is the best exercise for abs?",
        False,
        "unrelated"
    ),
    (
        "What is machine learning?",
        "How tall is Mount Everest?",
        False,
        "unrelated"
    ),

    # === 5. TIME-SENSITIVE QUERIES ===
    (
        "What's the weather in New York today?",
        "What's the weather in New York today?",
        True,
        "time_sensitive"
    ),
    (
        "What are today's top news headlines?",
        "What are today's top news headlines?",
        True,
        "time_sensitive"
    ),
    (
        "What's the current Bitcoin price?",
        "What's the current Bitcoin price?",
        True,
        "time_sensitive"
    ),

    # === 6. EDGE CASES ===
    # Special characters
    (
        "What is C++?",
        "What is C++?",
        True,
        "special_chars"
    ),
    (
        "What does 'déjà vu' mean?",
        "What does 'déjà vu' mean?",
        True,
        "special_chars"
    ),

    # Long queries
    (
        "Can you explain the process of photosynthesis in plants, including the light-dependent and light-independent reactions?",
        "Can you explain the process of photosynthesis in plants, including the light-dependent and light-independent reactions?",
        True,
        "long_query"
    ),

    # Short queries
    (
        "What is DNA?",
        "What is DNA?",
        True,
        "short_query"
    ),
    (
        "What is DNA?",
        "Define DNA",
        True,
        "short_query"
    ),

    # Question vs statement
    (
        "Tell me about renewable energy",
        "What is renewable energy?",
        True,
        "format_variation"
    ),

    # With filler words
    (
        "What exactly is quantum computing?",
        "What is quantum computing?",
        True,
        "filler_words"
    ),

    # === ADDITIONAL TEST CASES (70 more) ===
    
    # More exact duplicates
    (
        "Explain how neural networks work",
        "Explain how neural networks work",
        True,
        "exact_duplicate"
    ),
    (
        "What is the speed of light?",
        "What is the speed of light?",
        True,
        "exact_duplicate"
    ),
    (
        "How do I install Python?",
        "How do I install Python?",
        True,
        "exact_duplicate"
    ),

    # More paraphrases - question variations
    (
        "How does the internet work?",
        "Can you explain how the internet works?",
        True,
        "paraphrase"
    ),
    (
        "How does the internet work?",
        "Explain how the internet functions",
        True,
        "paraphrase"
    ),
    (
        "What is blockchain?",
        "Can you tell me what blockchain is?",
        True,
        "paraphrase"
    ),
    (
        "What is blockchain?",
        "Define blockchain",
        True,
        "paraphrase"
    ),
    (
        "What is cloud computing?",
        "Explain cloud computing to me",
        True,
        "paraphrase"
    ),
    (
        "What is cloud computing?",
        "What does cloud computing mean?",
        True,
        "paraphrase"
    ),
    (
        "How does GPS work?",
        "Can you explain GPS?",
        True,
        "paraphrase"
    ),
    (
        "How does GPS work?",
        "What is GPS and how does it function?",
        True,
        "paraphrase"
    ),
    (
        "What is cybersecurity?",
        "Tell me about cybersecurity",
        True,
        "paraphrase"
    ),
    (
        "What is cybersecurity?",
        "What does cybersecurity mean?",
        True,
        "paraphrase"
    ),

    # More abbreviation tests
    (
        "What is natural language processing?",
        "What is NLP?",
        True,
        "paraphrase_abbreviation"
    ),
    (
        "What is deep learning?",
        "What is DL?",
        True,
        "paraphrase_abbreviation"
    ),
    (
        "What is computer vision?",
        "What is CV?",
        True,
        "paraphrase_abbreviation"
    ),
    (
        "What is reinforcement learning?",
        "What is RL?",
        True,
        "paraphrase_abbreviation"
    ),
    (
        "What is a graphics processing unit?",
        "What is a GPU?",
        True,
        "paraphrase_abbreviation"
    ),
    (
        "What is a central processing unit?",
        "What is a CPU?",
        True,
        "paraphrase_abbreviation"
    ),
    (
        "What is structured query language?",
        "What is SQL?",
        True,
        "paraphrase_abbreviation"
    ),
    (
        "What is an application programming interface?",
        "What is an API?",
        True,
        "paraphrase_abbreviation"
    ),
    (
        "What is user interface?",
        "What is UI?",
        True,
        "paraphrase_abbreviation"
    ),
    (
        "What is user experience?",
        "What is UX?",
        True,
        "paraphrase_abbreviation"
    ),
    (
        "What is continuous integration?",
        "What is CI?",
        True,
        "paraphrase_abbreviation"
    ),
    (
        "What is continuous delivery?",
        "What is CD?",
        True,
        "paraphrase_abbreviation"
    ),

    # Synonym variations
    (
        "What is the largest planet?",
        "What is the biggest planet?",
        True,
        "paraphrase"
    ),
    (
        "What is the fastest animal?",
        "What is the quickest animal?",
        True,
        "paraphrase"
    ),
    (
        "How do I learn programming?",
        "How can I learn coding?",
        True,
        "paraphrase"
    ),
    (
        "What is the best programming language?",
        "What is the top programming language?",
        None,  # "best" vs "top" - similar but might have different interpretations
        "paraphrase"
    ),
    (
        "How do I start a business?",
        "How can I begin a business?",
        True,
        "paraphrase"
    ),
    (
        "What causes rain?",
        "What makes it rain?",
        True,
        "paraphrase"
    ),
    (
        "How do I lose weight?",
        "How can I reduce weight?",
        True,
        "paraphrase"
    ),
    (
        "What is the meaning of life?",
        "What is life's purpose?",
        None,  # Philosophical - might have different interpretations
        "paraphrase"
    ),

    # Plural/singular variations
    (
        "What is a neuron?",
        "What are neurons?",
        True,
        "paraphrase"
    ),
    (
        "What is a database?",
        "What are databases?",
        True,
        "paraphrase"
    ),
    (
        "How does a car engine work?",
        "How do car engines work?",
        True,
        "paraphrase"
    ),

    # Question format variations
    (
        "Explain quantum physics",
        "What is quantum physics?",
        True,
        "format_variation"
    ),
    (
        "Tell me about black holes",
        "What are black holes?",
        True,
        "format_variation"
    ),
    (
        "Describe the water cycle",
        "What is the water cycle?",
        True,
        "format_variation"
    ),
    (
        "How do I cook pasta?",
        "What's the way to cook pasta?",
        True,
        "format_variation"
    ),
    (
        "Why is the sky blue?",
        "What makes the sky blue?",
        True,
        "format_variation"
    ),

    # More related but different queries
    (
        "What is Python?",
        "How do I learn Python?",
        False,
        "related_different"
    ),
    (
        "What is Python?",
        "What are Python libraries?",
        False,
        "related_different"
    ),
    (
        "What is machine learning?",
        "What are machine learning algorithms?",
        False,
        "related_different"
    ),
    (
        "What is machine learning?",
        "How do I implement machine learning?",
        False,
        "related_different"
    ),
    (
        "What is the capital of France?",
        "What is the largest city in France?",
        False,
        "related_different"
    ),
    (
        "What is the capital of France?",
        "How many people live in France?",
        False,
        "related_different"
    ),
    (
        "Who invented the telephone?",
        "What year was the telephone invented?",
        False,
        "related_different"
    ),
    (
        "Who invented the telephone?",
        "How does a telephone work?",
        False,
        "related_different"
    ),
    (
        "What is artificial intelligence?",
        "What are the applications of AI?",
        False,
        "related_different"
    ),
    (
        "What is artificial intelligence?",
        "How is AI used in healthcare?",
        False,
        "related_different"
    ),
    (
        "What is DNA?",
        "What is RNA?",
        False,
        "related_different"
    ),
    (
        "What is DNA?",
        "How is DNA sequenced?",
        False,
        "related_different"
    ),

    # More unrelated queries
    (
        "What is the capital of France?",
        "How do I make coffee?",
        False,
        "unrelated"
    ),
    (
        "What is machine learning?",
        "What is the recipe for chocolate cake?",
        False,
        "unrelated"
    ),
    (
        "How does photosynthesis work?",
        "What is the best smartphone?",
        False,
        "unrelated"
    ),
    (
        "What is Python?",
        "How do I change a tire?",
        False,
        "unrelated"
    ),
    (
        "What is blockchain?",
        "What is the weather like?",
        False,
        "unrelated"
    ),

    # More time-sensitive queries
    (
        "What's the weather today?",
        "What's the weather today?",
        True,
        "time_sensitive"
    ),
    (
        "What are today's stock prices?",
        "What are today's stock prices?",
        True,
        "time_sensitive"
    ),
    (
        "What's the latest news?",
        "What's the latest news?",
        True,
        "time_sensitive"
    ),
    (
        "What are today's sports scores?",
        "What are today's sports scores?",
        True,
        "time_sensitive"
    ),
    (
        "What's the current time?",
        "What's the current time?",
        True,
        "time_sensitive"
    ),

    # More special characters and technical terms
    (
        "What is C#?",
        "What is C#?",
        True,
        "special_chars"
    ),
    (
        "What is .NET?",
        "What is .NET?",
        True,
        "special_chars"
    ),
    (
        "What is Node.js?",
        "What is Node.js?",
        True,
        "special_chars"
    ),
    (
        "What is React.js?",
        "What is React.js?",
        True,
        "special_chars"
    ),
    (
        "What is 5G?",
        "What is 5G?",
        True,
        "special_chars"
    ),

    # More long queries
    (
        "Can you explain the theory of relativity, including both special and general relativity, and how it relates to space-time?",
        "Can you explain the theory of relativity, including both special and general relativity, and how it relates to space-time?",
        True,
        "long_query"
    ),
    (
        "What are the main differences between supervised and unsupervised machine learning, and when should each be used?",
        "What are the main differences between supervised and unsupervised machine learning, and when should each be used?",
        True,
        "long_query"
    ),

    # More short queries
    (
        "What is RNA?",
        "What is RNA?",
        True,
        "short_query"
    ),
    (
        "What is API?",
        "What is API?",
        True,
        "short_query"
    ),
    (
        "What is HTTP?",
        "What is HTTP?",
        True,
        "short_query"
    ),
    (
        "What is HTTPS?",
        "What is HTTPS?",
        True,
        "short_query"
    ),

    # Negation variations
    (
        "What is not machine learning?",
        "What is machine learning?",
        False,  # Negation changes meaning
        "negation"
    ),
    (
        "What is the opposite of hot?",
        "What is hot?",
        False,  # Different concepts
        "negation"
    ),

    # Context variations
    (
        "What is Python?",
        "In programming, what is Python?",
        True,
        "context_variation"
    ),
    (
        "What is Java?",
        "In computer science, what is Java?",
        True,
        "context_variation"
    ),

    # Filler words variations
    (
        "What really is blockchain?",
        "What is blockchain?",
        True,
        "filler_words"
    ),
    (
        "What actually is quantum computing?",
        "What is quantum computing?",
        True,
        "filler_words"
    ),
    (
        "Can you please explain neural networks?",
        "Explain neural networks",
        True,
        "filler_words"
    ),
]

# Separate test for load testing (simple queries)
LOAD_TEST_QUERIES = [
    "What is Python?",
    "How does the internet work?",
    "What is blockchain?",
    "Explain neural networks",
    "What is cloud computing?",
    "How does GPS work?",
    "What is cybersecurity?",
    "Explain cryptocurrency",
    "What is 5G technology?",
    "How does WiFi work?",
]

# Categories for reporting
CATEGORIES = {
    "exact_duplicate": "Exact Duplicates",
    "paraphrase": "Semantic Paraphrases",
    "paraphrase_abbreviation": "Abbreviation Matching",
    "related_different": "Related but Different",
    "unrelated": "Completely Unrelated",
    "time_sensitive": "Time-Sensitive",
    "special_chars": "Special Characters",
    "long_query": "Long Queries",
    "short_query": "Short Queries",
    "format_variation": "Format Variations",
    "filler_words": "Filler Words",
    "negation": "Negation Variations",
    "context_variation": "Context Variations",
}
