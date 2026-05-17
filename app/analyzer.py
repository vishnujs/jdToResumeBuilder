import re
from app.models import MasterResume

STOP_WORDS = {
    "a", "an", "the", "and", "or", "but", "in", "on", "at", "to", "for",
    "of", "with", "by", "from", "up", "about", "into", "through", "during",
    "is", "are", "was", "were", "be", "been", "being", "have", "has", "had",
    "do", "does", "did", "will", "would", "could", "should", "may", "might",
    "must", "shall", "can", "need", "dare", "ought", "used", "able",
    "this", "that", "these", "those", "it", "its", "we", "our", "you", "your",
    "they", "their", "what", "which", "who", "whom", "how", "when", "where",
    "why", "all", "each", "every", "both", "few", "more", "most", "other",
    "some", "such", "than", "too", "very", "just", "because", "as", "until",
    "while", "although", "though", "if", "unless", "since", "so", "yet",
    "not", "no", "nor", "only", "own", "same", "then", "there", "here",
    "well", "also", "work", "role", "team", "experience", "strong", "good",
    "new", "high", "large", "great", "excellent", "ability",
    "working", "looking", "including", "using", "use", "across",
    "within", "between", "without", "see", "get", "make", "like", "time",
    "one", "two", "three", "four", "five", "years", "year", "months",
    "join", "help", "build", "drive", "lead", "manage", "support",
    "plus", "bonus", "ideal", "preferred", "minimum", "required",
}


def _tokenize(text: str) -> set[str]:
    words = re.findall(r"[a-zA-Z][a-zA-Z0-9+#._-]{1,}", text.lower())
    return {w for w in words if w not in STOP_WORDS and len(w) > 2}


def _resume_to_text(master: MasterResume) -> str:
    parts = [master.summary]
    parts.extend(master.skills)
    for exp in master.experience:
        parts.append(exp.title)
        parts.append(exp.company)
        parts.extend(exp.highlights)
    for edu in master.education:
        parts.append(edu.degree)
        parts.append(edu.institution)
    for proj in master.projects:
        parts.append(proj.name)
        parts.append(proj.description)
    return " ".join(str(p) for p in parts if p)


def analyze_keyword_gap(master: MasterResume, jd_text: str) -> dict:
    resume_tokens = _tokenize(_resume_to_text(master))
    jd_tokens = _tokenize(jd_text)

    if not jd_tokens:
        return {"present": [], "missing": [], "score": 0}

    present = sorted(jd_tokens & resume_tokens)
    missing = sorted(jd_tokens - resume_tokens, key=lambda w: (-len(w), w))

    score = round(len(present) / len(jd_tokens) * 100, 1)

    return {
        "present": present,
        "missing": missing[:60],
        "score": score,
    }
