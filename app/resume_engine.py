import json
import logging
import os
import re
from jinja2 import Environment, FileSystemLoader, select_autoescape
from weasyprint import HTML as WeasyHTML
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from app.models import JobPosting, MasterResume
from app.config import settings
from app import llm
from app.md_parser import parse_markdown_resume
from app.parser import structure_jd

logger = logging.getLogger(__name__)

TEMPLATES_DIR = os.path.join(os.path.dirname(__file__), "templates")
env = Environment(
    loader=FileSystemLoader(TEMPLATES_DIR),
    autoescape=select_autoescape(["html", "xml"]),
)


def load_master_resume() -> MasterResume:
    path = settings.MASTER_RESUME_PATH
    if not os.path.exists(path):
        raise FileNotFoundError(f"Master resume not found at {path}")
    with open(path, "r", encoding="utf-8") as f:
        content = f.read()
    if path.lower().endswith(".json"):
        data = json.loads(content)
        return MasterResume.model_validate(data)
    elif path.lower().endswith(".md"):
        return parse_markdown_resume(content)
    else:
        try:
            data = json.loads(content)
            return MasterResume.model_validate(data)
        except json.JSONDecodeError:
            return parse_markdown_resume(content)


def _build_jd_block(description: str) -> str:
    """Extract the highest-signal JD content within a ~4000-char budget."""
    sections = structure_jd(description)

    # Priority order: requirements > responsibilities > nice_to_have > summary
    req = sections.get("requirements", "")[:2000]
    resp = sections.get("responsibilities", "")[:1500]
    nice = sections.get("nice_to_have", "")[:400]

    # If the parser found structured sections, use them; otherwise fall back to raw text
    has_sections = any([
        sections.get("requirements"),
        sections.get("responsibilities"),
        sections.get("nice_to_have"),
    ])

    if has_sections:
        parts = []
        if req:
            parts.append(f"REQUIREMENTS:\n{req}")
        if resp:
            parts.append(f"RESPONSIBILITIES:\n{resp}")
        if nice:
            parts.append(f"NICE TO HAVE:\n{nice}")
        return "\n\n".join(parts)

    return description[:4000]


def build_prompt(master_resume: MasterResume, job_posting: JobPosting) -> tuple[str, str]:
    master_json = json.dumps(master_resume.model_dump(), indent=2)
    jd_block = _build_jd_block(job_posting.description)

    system_prompt = (
        "You are a professional resume writer. "
        "You tailor resumes to match job descriptions using ONLY facts from the provided master resume. "
        "You NEVER invent companies, dates, technologies, or degrees. "
        "You rephrase bullet points to align with JD keywords and reorder skills by relevance. "
        "You ALWAYS return ONLY a valid JSON object matching the master resume structure. "
        "No markdown code blocks, no extra commentary."
    )

    user_prompt = f"""MASTER RESUME:
{master_json}

JOB DESCRIPTION:
{jd_block}

TAILORED RESUME (JSON only):
"""
    return system_prompt, user_prompt


def extract_json_from_text(text: str) -> dict:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    match = re.search(r"(\{.*\})", text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(1))
        except json.JSONDecodeError:
            pass
    raise ValueError("Could not extract valid JSON from LLM response")


async def tailor_resume_data(job_posting: JobPosting) -> MasterResume:
    master = load_master_resume()
    system_prompt, user_prompt = build_prompt(master, job_posting)
    logger.info("Sending prompt to LLM for %s @ %s", job_posting.job_title, job_posting.company_name)
    raw_response = await llm.generate(
        user_prompt=user_prompt,
        system_prompt=system_prompt,
        temperature=settings.LLM_TEMPERATURE,
        max_tokens=settings.LLM_MAX_TOKENS,
    )
    logger.debug("LLM raw response length: %d chars", len(raw_response))
    tailored_dict = extract_json_from_text(raw_response)
    return MasterResume.model_validate(tailored_dict)


def render_html(resume: MasterResume) -> str:
    template = env.get_template("resume.html")
    return template.render(resume=resume.model_dump())


def save_html(html: str, filepath: str):
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(html)


def save_pdf(html: str, filepath: str):
    WeasyHTML(string=html).write_pdf(filepath)


def save_docx(resume: MasterResume, filepath: str):
    doc = Document()
    style = doc.styles["Normal"]
    font = style.font
    font.name = "Calibri"
    font.size = Pt(11)
    font.color.rgb = RGBColor(0x1F, 0x29, 0x37)

    info = resume.personal_info
    p = doc.add_paragraph()
    run = p.add_run(info.name)
    run.bold = True
    run.font.size = Pt(20)
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER

    contact_parts = []
    if info.email: contact_parts.append(info.email)
    if info.phone: contact_parts.append(info.phone)
    if info.location: contact_parts.append(info.location)
    if info.linkedin: contact_parts.append(info.linkedin)
    if info.portfolio: contact_parts.append(info.portfolio)
    if contact_parts:
        p = doc.add_paragraph(" | ".join(contact_parts))
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER

    doc.add_paragraph()

    if resume.summary:
        p = doc.add_paragraph()
        run = p.add_run("Summary")
        run.bold = True
        run.font.size = Pt(14)
        doc.add_paragraph(resume.summary)

    if resume.skills:
        p = doc.add_paragraph()
        run = p.add_run("Skills")
        run.bold = True
        run.font.size = Pt(14)
        doc.add_paragraph(", ".join(resume.skills))

    if resume.experience:
        p = doc.add_paragraph()
        run = p.add_run("Experience")
        run.bold = True
        run.font.size = Pt(14)
        for exp in resume.experience:
            p = doc.add_paragraph()
            run = p.add_run(f"{exp.title}")
            run.bold = True
            run2 = p.add_run(f"  {exp.company}  {exp.start_date} – {exp.end_date or 'Present'}")
            run2.italic = True
            for hl in exp.highlights:
                doc.add_paragraph(hl, style="List Bullet")

    if resume.education:
        p = doc.add_paragraph()
        run = p.add_run("Education")
        run.bold = True
        run.font.size = Pt(14)
        for edu in resume.education:
            doc.add_paragraph(f"{edu.degree}, {edu.institution} ({edu.graduation_date or 'N/A'})")

    if resume.projects:
        p = doc.add_paragraph()
        run = p.add_run("Projects")
        run.bold = True
        run.font.size = Pt(14)
        for proj in resume.projects:
            doc.add_paragraph(f"{proj.name}: {proj.description}")

    doc.save(filepath)


async def generate_resume_files(job_posting: JobPosting, formats: list[str] = None) -> list[dict]:
    formats = formats or settings.DEFAULT_OUTPUT_FORMATS
    resume = await tailor_resume_data(job_posting)
    html_content = render_html(resume)

    base_name = (
        f"{resume.personal_info.name.replace(' ', '_')}"
        f"_{job_posting.company_name.replace(' ', '_')}"
        f"_{job_posting.job_id or 'job'}"
    )
    base_name = re.sub(r"[^\w_-]", "", base_name)[:100]

    os.makedirs(settings.OUTPUT_DIR, exist_ok=True)
    files = []

    if "html" in formats:
        path = os.path.join(settings.OUTPUT_DIR, f"{base_name}.html")
        save_html(html_content, path)
        files.append({"format": "html", "filename": f"{base_name}.html", "path": path})
        logger.info("Saved HTML resume: %s", path)

    if "pdf" in formats:
        path = os.path.join(settings.OUTPUT_DIR, f"{base_name}.pdf")
        save_pdf(html_content, path)
        files.append({"format": "pdf", "filename": f"{base_name}.pdf", "path": path})
        logger.info("Saved PDF resume: %s", path)

    if "docx" in formats:
        path = os.path.join(settings.OUTPUT_DIR, f"{base_name}.docx")
        save_docx(resume, path)
        files.append({"format": "docx", "filename": f"{base_name}.docx", "path": path})
        logger.info("Saved DOCX resume: %s", path)

    return files
