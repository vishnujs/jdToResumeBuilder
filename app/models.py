from datetime import date, datetime
from typing import Optional
from pydantic import BaseModel, Field

class PersonalInfo(BaseModel):
    name: str
    email: str
    phone: Optional[str] = None
    location: Optional[str] = None
    linkedin: Optional[str] = None
    portfolio: Optional[str] = None

class ExperienceItem(BaseModel):
    company: str
    title: str
    start_date: str
    end_date: Optional[str] = None
    location: Optional[str] = None
    highlights: list[str] = []

class EducationItem(BaseModel):
    institution: str
    degree: str
    graduation_date: Optional[str] = None

class ProjectItem(BaseModel):
    name: str
    description: str
    url: Optional[str] = None

class MasterResume(BaseModel):
    personal_info: PersonalInfo
    summary: str
    skills: list[str] = []
    experience: list[ExperienceItem] = []
    education: list[EducationItem] = []
    projects: list[ProjectItem] = []

class JobPosting(BaseModel):
    source_url: str
    site_type: str = "generic"
    job_title: str
    company_name: str
    job_id: Optional[str] = None
    posted_date: Optional[str] = None
    location: Optional[str] = None
    description: str
    raw_html: Optional[str] = None
    scraped_at: datetime = Field(default_factory=datetime.utcnow)

class ApplicationRecord(BaseModel):
    application_id: str
    date_applied: date
    company_name: str
    job_title: str
    job_id: Optional[str] = None
    posted_date: Optional[str] = None
    source_url: str
    jd_summary: str
    resume_file_path: str
    status: str = "applied"
    notes: str = ""
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

class TailorRequest(BaseModel):
    job_posting: JobPosting
    output_formats: list[str] = ["pdf", "docx", "html"]
    notes: str = ""

class StatusUpdateRequest(BaseModel):
    status: str
    notes: Optional[str] = None
