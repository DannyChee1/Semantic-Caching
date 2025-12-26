"""
Comprehensive abbreviation mapping for lexical matching.

Loaded once at startup for O(1) dictionary lookups.
"""

# Format: abbreviation -> list of full terms
ABBREVIATION_MAP = {
    # AI/ML
    'ai': ['artificial', 'intelligence'],
    'ml': ['machine', 'learning'],
    'dl': ['deep', 'learning'],
    'nlp': ['natural', 'language', 'processing'],
    'cv': ['computer', 'vision'],
    'rl': ['reinforcement', 'learning'],
    'gan': ['generative', 'adversarial', 'network'],
    'llm': ['large', 'language', 'model'],
    'gpt': ['generative', 'pre-trained', 'transformer'],
    'bert': ['bidirectional', 'encoder', 'representations', 'transformers'],
    
    # Technology
    'api': ['application', 'programming', 'interface'],
    'ui': ['user', 'interface'],
    'ux': ['user', 'experience'],
    'http': ['hypertext', 'transfer', 'protocol'],
    'https': ['hypertext', 'transfer', 'protocol', 'secure'],
    'url': ['uniform', 'resource', 'locator'],
    'uri': ['uniform', 'resource', 'identifier'],
    'html': ['hypertext', 'markup', 'language'],
    'css': ['cascading', 'style', 'sheets'],
    'js': ['javascript'],
    'json': ['javascript', 'object', 'notation'],
    'xml': ['extensible', 'markup', 'language'],
    'sql': ['structured', 'query', 'language'],
    'nosql': ['not', 'only', 'sql'],
    'rest': ['representational', 'state', 'transfer'],
    'graphql': ['graph', 'query', 'language'],
    'crud': ['create', 'read', 'update', 'delete'],
    'orm': ['object', 'relational', 'mapping'],
    'mvc': ['model', 'view', 'controller'],
    'mvp': ['minimum', 'viable', 'product'],
    'saas': ['software', 'as', 'a', 'service'],
    'paas': ['platform', 'as', 'a', 'service'],
    'iaas': ['infrastructure', 'as', 'a', 'service'],
    'ci': ['continuous', 'integration'],
    'cd': ['continuous', 'delivery'],
    'cicd': ['continuous', 'integration', 'continuous', 'delivery'],
    'devops': ['development', 'operations'],
    'kubernetes': ['kubernetes'],
    'k8s': ['kubernetes'],
    'docker': ['docker'],
    'aws': ['amazon', 'web', 'services'],
    'gcp': ['google', 'cloud', 'platform'],
    'azure': ['microsoft', 'azure'],
    
    # Business/Finance
    'ceo': ['chief', 'executive', 'officer'],
    'cto': ['chief', 'technology', 'officer'],
    'cfo': ['chief', 'financial', 'officer'],
    'cmo': ['chief', 'marketing', 'officer'],
    'kpi': ['key', 'performance', 'indicator'],
    'roi': ['return', 'on', 'investment'],
    'crm': ['customer', 'relationship', 'management'],
    'erp': ['enterprise', 'resource', 'planning'],
    'b2b': ['business', 'to', 'business'],
    'b2c': ['business', 'to', 'consumer'],
    'b2g': ['business', 'to', 'government'],
    
    # General
    'etc': ['et', 'cetera'],
    'ie': ['id', 'est'],
    'eg': ['exempli', 'gratia'],
    'vs': ['versus'],
    'aka': ['also', 'known', 'as'],
    'asap': ['as', 'soon', 'as', 'possible'],
    'fyi': ['for', 'your', 'information'],
    'tbd': ['to', 'be', 'determined'],
    'tba': ['to', 'be', 'announced'],
    'q&a': ['question', 'and', 'answer'],
    'faq': ['frequently', 'asked', 'questions'],
    'wip': ['work', 'in', 'progress'],
    'poc': ['proof', 'of', 'concept'],
    'mvp': ['minimum', 'viable', 'product'],
    
    # Medical/Science
    'dna': ['deoxyribonucleic', 'acid'],
    'rna': ['ribonucleic', 'acid'],
    'covid': ['coronavirus', 'disease'],
    'hiv': ['human', 'immunodeficiency', 'virus'],
    'aids': ['acquired', 'immunodeficiency', 'syndrome'],
    'adhd': ['attention', 'deficit', 'hyperactivity', 'disorder'],
    'ptsd': ['post', 'traumatic', 'stress', 'disorder'],
    
    # Education
    'phd': ['doctor', 'of', 'philosophy'],
    'ba': ['bachelor', 'of', 'arts'],
    'bs': ['bachelor', 'of', 'science'],
    'ma': ['master', 'of', 'arts'],
    'ms': ['master', 'of', 'science'],
    'mba': ['master', 'of', 'business', 'administration'],
}

# Reverse mapping: full terms -> abbreviation (for faster lookup)
# This allows checking if query has full terms and candidate has abbreviation
REVERSE_ABBREVIATION_MAP = {}
for abbrev, terms in ABBREVIATION_MAP.items():
    # Create a key from sorted terms for consistent lookup
    terms_key = ' '.join(sorted(terms))
    if terms_key not in REVERSE_ABBREVIATION_MAP:
        REVERSE_ABBREVIATION_MAP[terms_key] = []
    REVERSE_ABBREVIATION_MAP[terms_key].append(abbrev)

