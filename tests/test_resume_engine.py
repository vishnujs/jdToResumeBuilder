import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.models import JobPosting, MasterResume, PersonalInfo, ExperienceItem
from app.resume_engine import (
    _build_jd_block,
    build_prompt,
    extract_json_from_text,
    render_html,
)


# ── extract_json_from_text ────────────────────────────────────────────────

def test_extract_plain_json():
    raw = '{"personal_info": {"name": "Jane"}}'
    result = extract_json_from_text(raw)
    assert result["personal_info"]["name"] == "Jane"


def test_extract_json_with_markdown_fence():
    raw = '```json\n{"personal_info": {"name": "Jane"}}\n```'
    result = extract_json_from_text(raw)
    assert result["personal_info"]["name"] == "Jane"


def test_extract_json_embedded_in_text():
    raw = 'Here is the result: {"personal_info": {"name": "Jane"}} done.'
    result = extract_json_from_text(raw)
    assert result["personal_info"]["name"] == "Jane"


def test_extract_json_raises_on_garbage():
    with pytest.raises(ValueError, match="Could not extract"):
        extract_json_from_text("This is not JSON at all.")


# ── _build_jd_block ───────────────────────────────────────────────────────

def test_build_jd_block_falls_back_to_raw_when_no_sections():
    short = "We are looking for a great engineer."
    block = _build_jd_block(short)
    assert block == short


def test_build_jd_block_uses_structured_sections():
    jd = (
        "About us: We are a startup.\n\n"
        "Responsibilities:\nBuild things\nFix bugs\n\n"
        "Requirements:\nPython\n5 years experience\n\n"
        "Nice to have:\nKubernetes"
    )
    block = _build_jd_block(jd)
    assert "Requirements" in block or "requirements" in block.lower()
    assert "Responsibilities" in block or "responsibilities" in block.lower()


# ── build_prompt ─────────────────────────────────────────────────────────

def test_build_prompt_returns_two_strings():
    master = MasterResume(
        personal_info=PersonalInfo(name="Jane", email="jane@test.com"),
        summary="Engineer",
        skills=["Python"],
    )
    posting = JobPosting(
        source_url="https://example.com",
        job_title="Backend Engineer",
        company_name="Acme",
        description="We need Python skills. Requirements: 3 years experience.",
    )
    system, user = build_prompt(master, posting)
    assert isinstance(system, str)
    assert isinstance(user, str)
    assert "MASTER RESUME" in user
    assert "JOB DESCRIPTION" in user


# ── render_html ───────────────────────────────────────────────────────────

def test_render_html_contains_name():
    resume = MasterResume(
        personal_info=PersonalInfo(name="Jane Doe", email="jane@test.com"),
        summary="Skilled engineer",
        skills=["Python", "FastAPI"],
        experience=[
            ExperienceItem(
                company="Acme",
                title="Engineer",
                start_date="2022-01",
                highlights=["Built a thing"],
            )
        ],
    )
    html = render_html(resume)
    assert "Jane Doe" in html
    assert "Python" in html
    assert "Built a thing" in html
    # end_date=None should render as 'Present'
    assert "Present" in html


# ── analyzer integration ──────────────────────────────────────────────────

def test_keyword_gap_analysis():
    from app.analyzer import analyze_keyword_gap

    master = MasterResume(
        personal_info=PersonalInfo(name="Jane", email="jane@test.com"),
        summary="Python developer with FastAPI experience",
        skills=["Python", "FastAPI", "PostgreSQL"],
    )
    jd = "Looking for Python developer with Kubernetes and FastAPI skills."
    result = analyze_keyword_gap(master, jd)

    assert "python" in result["present"]
    assert "fastapi" in result["present"]
    assert "kubernetes" in result["missing"]
    assert 0 <= result["score"] <= 100
