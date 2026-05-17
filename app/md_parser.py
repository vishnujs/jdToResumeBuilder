"""Parse a Markdown master resume into a MasterResume model."""
import re
import yaml
from datetime import datetime
from app.models import (
    MasterResume,
    PersonalInfo,
    ExperienceItem,
    EducationItem,
    ProjectItem,
)

def _extract_yaml_frontmatter(text: str) -> tuple[dict, str]:
    """If markdown starts with ---, parse YAML frontmatter and return (data, remaining_text)."""
    if text.strip().startswith("---"):
        parts = text.split("---", 2)
        if len(parts) >= 3:
            try:
                fm = yaml.safe_load(parts[1])
                return (fm or {}), parts[2]
            except yaml.YAMLError:
                pass
    return {}, text

# Common resume section headers for boundary detection
_COMMON_SECTION_HEADERS = {
    "education", "academic background", "experience", "work experience",
    "professional experience", "employment", "major enterprise & cloud experience",
    "skills", "technical skills", "core competencies", "projects",
    "personal projects", "open source", "certifications", "awards",
    "publications", "languages", "interests", "references",
}

def _find_section(text: str, *headers: str) -> str:
    """Extract content under a header (case-insensitive). Breaks on same-or-higher level headers or any bold section header."""
    # Normalize headers for matching
    normalized_headers = [h.lower().strip() for h in headers]
    lines = text.splitlines()
    capture = False
    section_level = None
    buffer = []
    for line in lines:
        stripped = line.strip()
        # ATX headers: # Section
        header_match = re.match(r"^(#{1,6})\s+", stripped)
        # Bold headers: **Section**
        bold_match = re.match(r"^\*\*\s*(.+?)\s*\*\*$", stripped)
        if header_match:
            level = len(header_match.group(1))
            header_text = re.sub(r"^#{1,6}\s+", "", stripped).lower()
            if header_text in normalized_headers:
                if capture:
                    break  # Found next section header
                capture = True
                section_level = level
                continue
            elif capture and level <= section_level:
                break
        elif bold_match:
            header_text = bold_match.group(1).lower().strip()
            if header_text in normalized_headers:
                if capture:
                    break  # Found next section header
                capture = True
                section_level = 2  # Treat bold headers as level 2
                continue
            elif capture:
                # Stop at any other bold header that looks like a section header (all caps or in common list)
                if header_text in _COMMON_SECTION_HEADERS:
                    break
                # Heuristic: all uppercase (ignoring non-letters) is likely a section header
                original = bold_match.group(1).strip()
                alpha_orig = re.sub(r"[^A-Za-z]", "", original)
                if alpha_orig and alpha_orig.isupper():
                    break
        if capture:
            buffer.append(line)
    return "\n".join(buffer).strip()

def _parse_personal_info(text: str, frontmatter: dict) -> PersonalInfo:
    """Extract personal info from frontmatter or first lines of markdown."""
    # Frontmatter takes precedence
    if "personal_info" in frontmatter:
        return PersonalInfo.model_validate(frontmatter["personal_info"])

    # Heuristic: first non-empty line is often the name
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    name = lines[0] if lines else "Unknown"
    # Strip markdown header/bold syntax if present
    name = re.sub(r"^#{1,6}\s*", "", name).strip()
    name = re.sub(r"^\*\*|^__|\*\*$|__$", "", name).strip()
    email = None
    phone = None
    location = None
    linkedin = None
    portfolio = None

    for line in lines[:10]:
        if not email:
            m = re.search(r"[\w.-]+@[\w.-]+\.\w+", line)
            if m:
                email = m.group(0)
        if not phone:
            m = re.search(r"[\+]?[(]?[0-9]{1,4}[)]?[-\s\.]?[0-9]{1,4}[-\s\.]?[0-9]{1,9}", line)
            if m:
                phone = m.group(0)
        if not location:
            # Simple heuristic: line with city/state or "Remote"
            loc_match = re.search(r"\b([A-Z][a-z]+(?:\s[A-Z][a-z]+)?,\s*[A-Z]{2})\b|\bRemote\b|\b([A-Z][a-z]+,\s*[A-Za-z\s]+)\b", line)
            if loc_match:
                location = (loc_match.group(1) or loc_match.group(2) or loc_match.group(0)).strip("| -")
        if not linkedin:
            m = re.search(r"linkedin\.com/in/[\w-]+", line, re.IGNORECASE)
            if m:
                linkedin = f"https://{m.group(0)}"
        if not portfolio:
            urls = re.findall(r"https?://[^\s\)]+", line)
            for url in urls:
                if "linkedin" not in url.lower():
                    portfolio = url.rstrip(")")
                    break

    return PersonalInfo(
        name=name,
        email=email or "",
        phone=phone,
        location=location,
        linkedin=linkedin,
        portfolio=portfolio,
    )

def _parse_summary(text: str) -> str:
    """Extract summary from a 'Summary' or 'Profile' section."""
    section = _find_section(text, "Summary", "Profile", "About", "Professional Summary")
    if section:
        return section.strip()
    # Fallback: after name/contact, first substantial paragraph before any section header
    lines = text.splitlines()
    in_summary = False
    buffer = []
    for line in lines[1:]:  # skip name
        stripped = line.strip()
        if not stripped:
            if buffer:
                break
            continue
        # Stop at ATX headers or bold section headers
        if re.match(r"^#{1,3}\s", stripped):
            break
        if re.match(r"^\*\*\s*(EDUCATION|EXPERIENCE|WORK EXPERIENCE|PROFESSIONAL EXPERIENCE|SKILLS|CERTIFICATIONS|PROJECTS|OPEN SOURCE)\s*\*\*$", stripped, re.IGNORECASE):
            break
        # Skip contact/link lines and horizontal rules
        if re.search(r"linkedin\.com|github\.io|portfolio|@[\w.-]+\.\w+", stripped, re.IGNORECASE):
            continue
        if re.search(r"^[_\\-]{3,}$", stripped) or re.search(r"^(\\?_){10,}", stripped):
            continue
        # Start collecting on first substantial line (at least 50 chars)
        if not in_summary and len(stripped) >= 50:
            in_summary = True
        if in_summary:
            buffer.append(stripped)
    return " ".join(buffer).strip()

def _parse_skills(text: str) -> list[str]:
    """Extract skills from a Skills section."""
    section = _find_section(text, "Skills", "Technical Skills", "Core Competencies")
    if not section:
        return []
    # Could be a comma-separated list, bullet list, or pipe-separated
    skills = []
    # Remove markdown bullets
    cleaned = re.sub(r"^[-*]\s*", "", section, flags=re.MULTILINE)
    # Try splitting by commas or pipes first
    if "," in cleaned or "|" in cleaned:
        for part in re.split(r"[,|]", cleaned):
            part = part.strip()
            if part and len(part) < 50:
                skills.append(part)
    else:
        # Line-by-line
        for line in cleaned.splitlines():
            line = line.strip()
            if line and len(line) < 50:
                skills.append(line)
    return skills

def _parse_experience(text: str) -> list[ExperienceItem]:
    """Extract experience entries."""
    section = _find_section(text, "Experience", "Work Experience", "Professional Experience", "Employment", "MAJOR ENTERPRISE & CLOUD EXPERIENCE")
    if not section:
        return []

    items = []
    # Split by ### headers, blank lines followed by bold/title patterns, or company-date patterns
    blocks = re.split(r"\n(?=###\s|(\*\*|__)[^*]+\*\*\s*\||^[^\n]+\|\s*\d{4}|(\*\*|__)[^*]+\*\*\s+[A-Za-z]{3,4}\s+\d{4})", section, flags=re.MULTILINE)

    for block in blocks:
        if not block or not block.strip():
            continue
        block = block.strip()

        title = ""
        company = ""
        date_range = ""
        location = None

        # Pattern 1: ### Title at Company (Dates)
        m = re.search(
            r"#{1,3}\s*(.+?)\s+at\s+(.+?)\s*[\(\[]([^\)\]]+)[\)\]]",
            block, re.IGNORECASE,
        )
        if m:
            title = m.group(1).strip()
            company = m.group(2).strip()
            date_range = m.group(3).strip()
        else:
            # Pattern 2: **Title** | Company | Dates | Location
            m = re.search(
                r"(\*\*|__)([^*|]+)(\*\*|__)\s*\|\s*([^|]+)\|\s*([^|]+)(?:\|\s*(.+))?",
                block,
            )
            if m:
                title = m.group(2).strip()
                company = m.group(4).strip()
                date_range = m.group(5).strip()
            else:
                # Pattern 3: **Company – Location** Dates followed by ***Title***
                m = re.search(
                    r"(\*\*|__)([^*–—-]+?)\s*[-–—]\s*(.+?)(\*\*|__)\s+(.+)",
                    block, re.IGNORECASE,
                )
                if m:
                    company = m.group(2).strip()
                    location = m.group(3).strip()
                    date_range = m.group(5).strip()
                    # Look for title in the next line(s)
                    for line in block.splitlines()[1:]:
                        line = line.strip()
                        if not line:
                            continue
                        title_match = re.match(r"\*\*\*(.+?)\*\*\*", line)
                        if title_match:
                            title = title_match.group(1).strip()
                            break
                        # Also handle italic or plain text titles
                        if re.match(r"^\*[^*]+\*$", line):
                            title = line.strip("*").strip()
                            break
                        if line and not line.startswith("*") and not line.startswith("-"):
                            title = line.strip("*").strip()
                            break
                else:
                    # Pattern 4: Title - Company, Dates
                    m = re.search(
                        r"^(.+?)\s*[-–—]\s*(.+?)\s*[\(\[]([^\)\]]+)[\)\]]",
                        block, re.IGNORECASE | re.MULTILINE,
                    )
                    if m:
                        title = m.group(1).strip()
                        company = m.group(2).strip()
                        date_range = m.group(3).strip()
                    else:
                        continue

        if not title or not company:
            continue

        # Parse date range - handle both "2020-2022" and "Apr 2025 – May 2025" formats
        start_date = ""
        end_date = "present"
        # Try Month Year – Month Year / Year first
        dm = re.search(r"([A-Za-z]{3,9}\s+\d{4})\s*[-–—]\s*([A-Za-z]{3,9}\s+\d{4}|present|current|now)", date_range, re.IGNORECASE)
        if dm:
            start_date = dm.group(1)
            end_raw = dm.group(2).lower()
            end_date = "present" if end_raw in ("present", "current", "now") else dm.group(2)
        else:
            # Try Year – Year / present
            dm = re.search(r"(\d{4})\s*[-–—]\s*(\d{4}|present|current|now)", date_range, re.IGNORECASE)
            if dm:
                start_date = dm.group(1)
                end_raw = dm.group(2).lower()
                end_date = "present" if end_raw in ("present", "current", "now") else dm.group(2)
            else:
                start_date = date_range

        # Location fallback from block text if not extracted from title
        if not location:
            loc_match = re.search(r"\b(Remote|On-site|Hybrid|\w+,\s*\w{2})\b", block, re.IGNORECASE)
            if loc_match:
                location = loc_match.group(1)

        # Highlights - bullet points
        highlights = []
        for line in block.splitlines():
            line = line.strip()
            if re.match(r"^[-*]\s+", line):
                hl = re.sub(r"^[-*]\s+", "", line).strip()
                if hl:
                    highlights.append(hl)

        items.append(ExperienceItem(
            company=company,
            title=title,
            start_date=start_date,
            end_date=end_date,
            location=location,
            highlights=highlights,
        ))

    return items

def _parse_education(text: str) -> list[EducationItem]:
    """Extract education entries."""
    section = _find_section(text, "Education", "Academic Background")
    if not section:
        return []

    items = []
    lines = section.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        if not line or line.startswith("#"):
            i += 1
            continue

        # Skip environment lines and other non-education content
        if line.lower().startswith("environment:") or line.startswith("* ") or line.startswith("- "):
            i += 1
            continue

        # Pattern: **Degree** on one line, institution on next
        degree = None
        institution = None
        grad = None

        m = re.match(r"\*\*(.+?)\*\*", line)
        if m:
            degree = m.group(1).strip()
            # Look at next non-empty line for institution
            i += 1
            while i < len(lines):
                next_line = lines[i].strip()
                if next_line and not next_line.startswith("#"):
                    # Skip environment lines
                    if next_line.lower().startswith("environment:"):
                        i += 1
                        continue
                    # Pattern: Institution | Dates | Extra info
                    parts = re.split(r"\s*\|\s*", next_line)
                    institution = parts[0].strip()
                    if len(parts) > 1:
                        grad = parts[1].strip()
                    break
                i += 1
        else:
            # Pattern: Degree, Institution (Year) on single line
            m = re.search(r"(.+?)\s*,\s*(.+?)\s*[\(\[]([^\)\]]+)[\)\]]", line)
            if m:
                degree = m.group(1).strip("-* ")
                institution = m.group(2).strip()
                grad = m.group(3).strip()
            else:
                # Pattern: Institution - Degree
                m = re.search(r"(.+?)\s*[-–—]\s*(.+)", line)
                if m:
                    institution = m.group(1).strip("-* ")
                    degree = m.group(2).strip()

        if degree and institution:
            items.append(EducationItem(
                institution=institution,
                degree=degree,
                graduation_date=grad,
            ))
        i += 1
    return items

def _parse_projects(text: str) -> list[ProjectItem]:
    """Extract project entries."""
    section = _find_section(text, "Projects", "Personal Projects", "Open Source")
    if not section:
        return []

    items = []
    # Split by ### or bullet points with URLs
    blocks = re.split(r"\n(?=###\s|^[-*]\s+)", section, flags=re.MULTILINE)
    for block in blocks:
        block = block.strip()
        if not block:
            continue

        name = None
        url = None
        description = ""

        # Pattern 1: ### Project Name
        m = re.match(r"#{1,3}\s*(.+)", block)
        if m:
            name = m.group(1).strip()
        else:
            # Pattern 2: - **Project Name**: description
            m = re.match(r"[-*]\s*\*\*(.+?)\*\*\s*[:\-–]\s*(.+)", block, re.DOTALL)
            if m:
                name = m.group(1).strip()
                description = m.group(2).strip()
            else:
                # Pattern 3: plain bullet
                m = re.match(r"[-*]\s*(.+)", block, re.DOTALL)
                if m:
                    desc = m.group(1).strip()
                    # Try to extract name before colon
                    nm = re.match(r"(.+?)\s*[:\-–]\s*(.+)", desc, re.DOTALL)
                    if nm:
                        name = nm.group(1).strip()
                        description = nm.group(2).strip()
                    else:
                        name = desc[:60]
                        description = desc

        # Extract URL
        url_match = re.search(r"https?://[^\s\)]+", block)
        if url_match:
            url = url_match.group(0)

        if name:
            # Remove URL from description if already captured
            if url and url in description:
                description = description.replace(url, "").strip(" -–")
            items.append(ProjectItem(
                name=name,
                description=description or "",
                url=url,
            ))
    return items

def parse_markdown_resume(text: str) -> MasterResume:
    """Parse a Markdown resume string into a MasterResume model."""
    frontmatter, body = _extract_yaml_frontmatter(text)

    personal_info = _parse_personal_info(body, frontmatter)
    summary = frontmatter.get("summary") or _parse_summary(body)
    skills = frontmatter.get("skills") or _parse_skills(body)
    experience = frontmatter.get("experience") or _parse_experience(body)
    education = frontmatter.get("education") or _parse_education(body)
    projects = frontmatter.get("projects") or _parse_projects(body)

    # Validate experience if from frontmatter
    if isinstance(experience, list) and experience and isinstance(experience[0], dict):
        experience = [ExperienceItem.model_validate(e) for e in experience]
    if isinstance(education, list) and education and isinstance(education[0], dict):
        education = [EducationItem.model_validate(e) for e in education]
    if isinstance(projects, list) and projects and isinstance(projects[0], dict):
        projects = [ProjectItem.model_validate(p) for p in projects]

    return MasterResume(
        personal_info=personal_info,
        summary=summary,
        skills=skills,
        experience=experience,
        education=education,
        projects=projects,
    )
