import re
from bs4 import BeautifulSoup

def clean_jd_text(raw_html: str) -> str:
    soup = BeautifulSoup(raw_html, "lxml")
    text = soup.get_text(separator="\n", strip=True)
    # Normalize whitespace
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r"[ \t]+", " ", text)
    return text.strip()

def structure_jd(text: str) -> dict:
    """
    Attempt to split JD into sections based on common headers.
    Returns a dict with keys like summary, responsibilities, requirements, nice_to_have.
    """
    sections = {
        "summary": "",
        "responsibilities": "",
        "requirements": "",
        "nice_to_have": "",
        "full_text": text,
    }

    # Common header patterns (case-insensitive)
    resp_patterns = re.compile(
        r"(?:what you.ll do|responsibilities|duties|key responsibilities|role overview|the role|position overview)",
        re.IGNORECASE,
    )
    req_patterns = re.compile(
        r"(?:requirements|qualifications|what you need|must have|required skills|basic qualifications|minimum qualifications)",
        re.IGNORECASE,
    )
    nice_patterns = re.compile(
        r"(?:nice to have|preferred qualifications|bonus|plus|preferred skills|ideal candidate)",
        re.IGNORECASE,
    )
    about_patterns = re.compile(
        r"(?:about the role|about this role|job description|overview)",
        re.IGNORECASE,
    )

    # Simple heuristic: split by lines that look like headers
    lines = text.splitlines()
    current_section = "summary"
    buffer = []

    for line in lines:
        stripped = line.strip()
        if len(stripped) < 60 and stripped.endswith((":", "...")) is False:
            lower = stripped.lower()
            if resp_patterns.search(lower):
                sections[current_section] = "\n".join(buffer).strip()
                buffer = []
                current_section = "responsibilities"
                continue
            if req_patterns.search(lower):
                sections[current_section] = "\n".join(buffer).strip()
                buffer = []
                current_section = "requirements"
                continue
            if nice_patterns.search(lower):
                sections[current_section] = "\n".join(buffer).strip()
                buffer = []
                current_section = "nice_to_have"
                continue
            if about_patterns.search(lower) and current_section == "summary":
                # about section usually comes before responsibilities
                pass
        buffer.append(line)

    sections[current_section] = "\n".join(buffer).strip()
    return sections
