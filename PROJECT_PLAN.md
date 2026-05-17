# Project Plan: JD-to-Resume Builder & Job Application Tracker

## 1. Executive Summary

Build a **local web application** that:
1. Accepts a Job Description (JD) via **URL (scraped with Playwright)** or **copy-paste**.
2. Extracts structured metadata: **Job ID, Posted Date, Company Name, Title, Location, Description**.
3. Uses a **Local LLM (via Ollama)** to auto-generate a resume tailored to the JD.
4. Exports the tailored resume to **PDF, DOCX, and HTML** from a **Markdown/JSON master resume**.
5. Maintains a **JSON/CSV record** of every job application, linking the JD, metadata, generated resume filename, and application date.

---

## 2. User Requirements (Confirmed)

| Requirement | Decision |
|-------------|----------|
| **Resume Input Format** | Master resume stored as Markdown or JSON; supports multiple sections (experience, skills, education, projects). |
| **Resume Output Format** | PDF, DOCX, HTML generated from the master template. |
| **Application Type** | Local web application (browser-based UI, runs on localhost). |
| **AI Modification Mode** | AI **auto-generates** a new tailored resume for each JD. User can review before saving. |
| **Job Site Support** | LinkedIn, Indeed, Glassdoor, Greenhouse, Lever, Workday, and **generic fallback** for any career page. |
| **Record Storage** | JSON files (primary) + CSV export for easy spreadsheet viewing. |
| **AI Engine** | **Local LLM** via Ollama (e.g., Llama 3, Mistral, or similar). No cloud API keys required. |

---

## 3. Tech Stack

| Layer | Technology | Reason |
|-------|-----------|--------|
| **Backend Framework** | Python + **FastAPI** | Lightweight, async-native, easy to serve a local UI. |
| **Web Scraping** | **Playwright** (headless) | Handles JavaScript-heavy sites (LinkedIn, Workday), supports stealth mode, can extract rendered DOM. |
| **HTML Parsing** | BeautifulSoup4 + lxml | Fallback/extraction helper for static HTML snippets. |
| **LLM Interface** | **Ollama** (local) | Runs entirely offline. Communicate via HTTP API (`/api/generate`). |
| **Template Engine** | **Jinja2** | Render Markdown/HTML resume templates dynamically. |
| **PDF Generation** | WeasyPrint or Playwright PDF | Convert rendered HTML resume to PDF. |
| **DOCX Generation** | python-docx | Generate Word documents from structured JSON resume data. |
| **Frontend** | Vanilla JavaScript + lightweight CSS (Picnic CSS or Water.css) | No build step required; keeps the project simple and dependency-light. |
| **Data Storage** | JSON files on disk | Simple, human-readable, version-control friendly. |
| **Data Export** | CSV (via Python `csv` module) | For easy import into Excel/Google Sheets. |

---

## 4. Architecture Overview

```
┌─────────────────────────────────────────────────────────────┐
│                     Browser (Frontend)                      │
│  ┌─────────────┐  ┌──────────────┐  ┌─────────────────────┐ │
│  │ Paste JD    │  │ Enter JD URL │  │ View Application Log │ │
│  │ (Textarea)  │  │ (Input)      │  │ (Table/List)        │ │
│  └─────────────┘  └──────────────┘  └─────────────────────┘ │
└──────────────────────────┬──────────────────────────────────┘
                           │ HTTP (localhost:8000)
┌──────────────────────────▼──────────────────────────────────┐
│                    FastAPI Backend                          │
│  ┌─────────────┐  ┌──────────────┐  ┌─────────────────────┐ │
│  │ JD Parser   │  │ Resume Gen   │  │ Application Tracker │ │
│  │ (URL/Text)  │  │ (LLM + Templ)│  │ (JSON/CSV CRUD)     │ │
│  └─────────────┘  └──────────────┘  └─────────────────────┘ │
│  ┌─────────────┐  ┌──────────────┐                          │
│  │ Playwright  │  │ Ollama API   │                          │
│  │ Scraper     │  │ Client       │                          │
│  └─────────────┘  └──────────────┘                          │
└─────────────────────────────────────────────────────────────┘
                           │
        ┌──────────────────┼──────────────────┐
        ▼                  ▼                  ▼
  ┌──────────┐      ┌──────────┐      ┌─────────────┐
  │ Ollama   │      │ JSON/CSV │      │ File System │
  │ (Local)  │      │ Storage  │      │ (Resumes)   │
  └──────────┘      └──────────┘      └─────────────┘
```

---

## 5. Core Modules & Responsibilities

### 5.1 Module: `scraper` (JD Acquisition)
**File:** `app/scraper.py`

**Responsibilities:**
- Accept a URL and determine the site type (LinkedIn, Indeed, Greenhouse, Lever, Workday, Generic).
- Use **Playwright** to launch a headless browser, navigate to the URL, wait for the page to render, and extract the full page HTML.
- Apply site-specific selectors (if known) or generic heuristics to extract:
  - `job_title`
  - `company_name`
  - `job_id` (if visible in URL or DOM)
  - `posted_date` (if visible)
  - `location`
  - `job_description` (full text)
  - `source_url`
- Return a standardized `JobPosting` dataclass.
- If extraction fails, return the raw HTML/text and flag it for manual review.

**Key Functions:**
```python
async def fetch_job_from_url(url: str) -> JobPosting
```

**Playwright Configuration:**
- Use `headless=True`.
- Set a realistic User-Agent.
- Use `stealth` plugin or manual fingerprint evasion if needed (for LinkedIn).
- Set reasonable timeouts (10-15s) and handle CAPTCHA/network errors gracefully.

---

### 5.2 Module: `parser` (JD Text Processing)
**File:** `app/parser.py`

**Responsibilities:**
- Clean and normalize raw job description text (remove HTML tags, normalize whitespace).
- Extract keywords/skills using simple NLP or regex (optional enhancement).
- Structure the JD into sections: Summary, Responsibilities, Requirements, Nice-to-Have.

**Key Functions:**
```python
def clean_jd_text(raw_html: str) -> str
def structure_jd(text: str) -> dict
```

---

### 5.3 Module: `resume_engine` (Resume Tailoring)
**File:** `app/resume_engine.py`

**Responsibilities:**
- Load the **master resume** from `data/master_resume.json` (structured format) or `data/master_resume.md`.
- Build a rich prompt for the Local LLM containing:
  - The master resume (as JSON or Markdown).
  - The structured JD.
  - Instructions: "Tailor the resume to match this job description. Emphasize relevant skills and experience. Do not invent facts. Rephrase bullet points to align with JD keywords."
- Send the prompt to **Ollama** (`POST /api/generate`) with a suitable model (e.g., `llama3`, `mistral`, `codellama`).
- Parse the LLM response into a structured resume object.
- Render the tailored resume through **Jinja2 templates** into:
  - HTML (`output/{company}_{job_id}_resume.html`)
  - PDF (via WeasyPrint or Playwright from HTML)
  - DOCX (via `python-docx`)

**Key Functions:**
```python
async def tailor_resume(master_resume: dict, job_posting: JobPosting) -> dict
def render_resume(resume_data: dict, format: str) -> str  # returns file path
```

**Prompt Engineering Notes:**
- Use a system prompt that constrains the LLM: "You are a professional resume writer. You only use facts from the provided master resume. You rephrase and reorder to match the job description. You never hallucinate companies, dates, or technologies not present in the master resume."
- Consider few-shot prompting with 1-2 examples for better quality.

---

### 5.4 Module: `tracker` (Application History)
**File:** `app/tracker.py`

**Responsibilities:**
- Maintain a master log file: `data/applications.json` (list of application records).
- Each record contains:
  ```json
  {
    "application_id": "uuid",
    "date_applied": "2024-05-04",
    "company_name": "Acme Corp",
    "job_title": "Senior Python Developer",
    "job_id": "12345",
    "posted_date": "2024-04-30",
    "source_url": "https://...",
    "jd_summary": "...",
    "resume_file_path": "output/acme_12345_resume.pdf",
    "status": "applied|interview|rejected|offer",
    "notes": ""
  }
  ```
- Provide CRUD operations: add, list, update status, delete.
- Export to CSV: `data/applications.csv` on demand or auto-sync.

**Key Functions:**
```python
def log_application(record: dict) -> str  # returns application_id
def list_applications(filters: dict = None) -> list
def update_status(application_id: str, status: str)
def export_to_csv()
```

---

### 5.5 Module: `api` (FastAPI Endpoints)
**File:** `app/main.py`

**Responsibilities:**
- Serve the frontend static files (`static/`, `templates/`).
- Expose RESTful endpoints:

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/api/jd/from-url` | Submit a URL; scraper fetches JD. |
| `POST` | `/api/jd/from-text` | Submit copy-pasted JD text. |
| `POST` | `/api/resume/tailor` | Trigger resume generation for a given JD. |
| `GET`  | `/api/resume/download/{filename}` | Download generated resume. |
| `POST` | `/api/applications` | Log a new application. |
| `GET`  | `/api/applications` | List all applications. |
| `PUT`  | `/api/applications/{id}` | Update application status/notes. |
| `GET`  | `/api/applications/export` | Download CSV export. |

---

### 5.6 Module: `frontend` (UI)
**Files:** `static/index.html`, `static/app.js`, `static/style.css`

**Responsibilities:**
- Provide a clean single-page interface with three main tabs:
  1. **New Application**: Input URL or paste JD. Preview extracted metadata. Trigger resume generation. Download outputs.
  2. **Application History**: Searchable table of past applications. Update status. View linked resume files.
  3. **Settings**: Configure Ollama model, master resume upload/edit, export preferences.

---

## 6. Data Models

### 6.1 Master Resume Schema (`data/master_resume.json`)
```json
{
  "personal_info": {
    "name": "Jane Doe",
    "email": "jane@example.com",
    "phone": "+1-555-1234",
    "location": "San Francisco, CA",
    "linkedin": "https://linkedin.com/in/janedoe",
    "portfolio": "https://janedoe.dev"
  },
  "summary": "Experienced software engineer...",
  "skills": ["Python", "FastAPI", "PostgreSQL", "Docker", "AWS"],
  "experience": [
    {
      "company": "TechCorp",
      "title": "Senior Engineer",
      "start_date": "2022-01",
      "end_date": "present",
      "location": "Remote",
      "highlights": [
        "Built REST APIs serving 1M+ daily requests using FastAPI",
        "Led migration from monolith to microservices"
      ]
    }
  ],
  "education": [
    {
      "institution": "State University",
      "degree": "B.S. Computer Science",
      "graduation_date": "2020-05"
    }
  ],
  "projects": [
    {
      "name": "Open Source CLI Tool",
      "description": "A Python CLI for automating deployments",
      "url": "https://github.com/janedoe/tool"
    }
  ]
}
```

### 6.2 Job Posting Schema
```python
class JobPosting(BaseModel):
    source_url: str
    site_type: str  # linkedin, indeed, greenhouse, lever, workday, generic
    job_title: str
    company_name: str
    job_id: Optional[str]
    posted_date: Optional[str]
    location: Optional[str]
    description: str
    raw_html: Optional[str]
    scraped_at: datetime
```

### 6.3 Application Record Schema
```python
class ApplicationRecord(BaseModel):
    application_id: str  # UUID
    date_applied: date
    company_name: str
    job_title: str
    job_id: Optional[str]
    posted_date: Optional[str]
    source_url: str
    jd_summary: str
    resume_file_path: str
    status: str  # applied, interview, rejected, offer, withdrawn
    notes: str
```

---

## 7. Project Directory Structure

```
jdToResumeBuilder/
├── AGENTS.md                  # Project conventions for AI agents
├── PROJECT_PLAN.md            # This document
├── README.md                  # Setup & usage guide
├── requirements.txt           # Python dependencies
├── pyproject.toml             # Modern Python packaging (optional)
├── data/
│   ├── master_resume.json     # User's master resume (user-managed)
│   ├── master_resume.md       # Alternative markdown master resume
│   ├── applications.json      # Master application log
│   └── applications.csv       # Auto-exported CSV mirror
├── output/
│   └── {company}_{job_id}_resume.{pdf,docx,html}
├── app/
│   ├── __init__.py
│   ├── main.py                # FastAPI app & routes
│   ├── config.py              # Settings (Ollama URL, model name, paths)
│   ├── models.py              # Pydantic models
│   ├── scraper.py             # Playwright-based JD scraper
│   ├── parser.py              # JD text cleaning & structuring
│   ├── resume_engine.py       # LLM prompting & resume generation
│   ├── tracker.py             # Application history CRUD + CSV export
│   └── templates/             # Jinja2 resume templates
│       ├── resume.html        # HTML template for rendering
│       └── resume.md          # Markdown template (optional)
├── static/
│   ├── index.html             # Main SPA
│   ├── app.js                 # Frontend logic
│   └── style.css              # Styles
└── tests/
    ├── test_scraper.py
    ├── test_resume_engine.py
    └── test_tracker.py
```

---

## 8. Implementation Phases

### Phase 1: Foundation & Data Layer (Week 1)
1. Initialize Python project with `requirements.txt`.
2. Set up FastAPI skeleton (`main.py`) serving static files.
3. Define Pydantic models (`models.py`).
4. Implement `tracker.py`: JSON read/write, CSV export.
5. Create sample `data/master_resume.json`.
6. Build basic frontend HTML/JS shell with tabs.

### Phase 2: Scraping & JD Ingestion (Week 1-2)
1. Install and configure Playwright.
2. Implement `scraper.py`:
   - Generic fetcher (works for any URL).
   - Site-specific extractors for LinkedIn, Indeed, Greenhouse, Lever.
   - Metadata extraction: title, company, job ID, posted date.
3. Implement `/api/jd/from-url` and `/api/jd/from-text` endpoints.
4. Wire frontend to submit URLs/text and display extracted metadata.

### Phase 3: LLM Integration & Resume Tailoring (Week 2-3)
1. Install and configure **Ollama** locally.
2. Implement `resume_engine.py`:
   - Prompt builder.
   - Ollama API client.
   - Response parser.
3. Create Jinja2 HTML resume template.
4. Implement PDF generation (WeasyPrint) and DOCX generation (python-docx).
5. Build `/api/resume/tailor` endpoint.
6. Frontend: "Generate Resume" button with preview and download links.

### Phase 4: Application Tracking UI (Week 3)
1. Implement full application history table in frontend.
2. Wire status updates and notes.
3. Add search/filter capabilities.
4. Add CSV export button.

### Phase 5: Polish & Robustness (Week 4)
1. Add error handling (network failures, LLM timeouts, malformed HTML).
2. Add loading states and user feedback in UI.
3. Write unit tests for `tracker`, `parser`, and `resume_engine`.
4. Add a settings page for Ollama model selection and master resume upload.
5. Documentation: `README.md` with setup instructions.

---

## 9. Configuration (`app/config.py`)

```python
from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    APP_NAME: str = "JD Resume Builder"
    DATA_DIR: str = "data"
    OUTPUT_DIR: str = "output"
    OLLAMA_HOST: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "llama3"  # or mistral, codellama, etc.
    MASTER_RESUME_PATH: str = "data/master_resume.json"
    APPLICATIONS_JSON_PATH: str = "data/applications.json"
    APPLICATIONS_CSV_PATH: str = "data/applications.csv"
    DEFAULT_OUTPUT_FORMATS: list = ["pdf", "docx", "html"]
    
    class Config:
        env_file = ".env"

settings = Settings()
```

---

## 10. Key Design Decisions & Rationale

| Decision | Rationale |
|----------|-----------|
| **Local LLM (Ollama)** | Zero API cost, full privacy, works offline. Trade-off: requires decent local hardware (8GB+ RAM recommended). |
| **Master Resume in JSON** | Structured data is easy to manipulate programmatically and feed into LLM prompts. Markdown is supported as an alternative. |
| **Playwright over requests/bs4 alone** | Modern job sites (LinkedIn, Workday) are heavily JavaScript-rendered. Playwright guarantees we see what a human sees. |
| **JSON/CSV over SQL DB** | Simpler to inspect, backup, and version control. No DB server required. |
| **FastAPI + Vanilla JS** | Avoids heavy frontend build pipelines. FastAPI's async support pairs well with Playwright and Ollama calls. |
| **Auto-generate + Review** | The AI creates the draft, but the frontend presents it for user review before saving, preventing blind submission of hallucinated content. |

---

## 11. Risks & Mitigations

| Risk | Mitigation |
|------|------------|
| **LinkedIn blocks scraping** | Use Playwright stealth plugins; rate-limit requests; fallback to manual paste. |
| **LLM hallucinates resume facts** | Strict system prompt + "facts only" constraint; always show user a diff before saving. |
| **Ollama not installed / model missing** | Check Ollama health on startup; show clear setup instructions in README and UI. |
| **JD page structure changes** | Build generic heuristic extractors as fallback; log failures for manual review. |
| **Large LLM context windows** | If master resume + JD exceeds context, truncate non-critical sections (e.g., oldest jobs) or use a model with a larger context window (e.g., Llama 3 70B, Mistral 7B). |

---

## 12. Setup Prerequisites (For User)

Before running the application, the user must have:
1. **Python 3.10+** installed.
2. **Ollama** installed and running locally ([https://ollama.com](https://ollama.com)).
3. At least one model pulled in Ollama: `ollama pull llama3` (or preferred model).
4. **Playwright browsers** installed: `playwright install chromium`.
5. A `master_resume.json` file created in the `data/` directory.

---

## 13. Future Enhancements (Out of Scope for V1)

- Browser extension to one-click capture JDs from the current tab.
- Cover letter generation alongside resume tailoring.
- Integration with Google Sheets API for live cloud sync.
- Email reminder follow-ups for applications.
- ATS compatibility score (keyword match percentage).
- Multi-resume profiles (e.g., "Frontend-focused" vs "Backend-focused" masters).

---

## 14. Open Questions / Remaining Gaps

Even after this plan, the following items require user clarification before implementation begins:

1. **Should the system store the original JD text in full, or just a summary?** (Storage size vs. completeness.)
2. **Should the AI be allowed to reorder sections (e.g., move Skills above Experience), or only rewrite bullet points?**
3. **Do you want the application tracker to support multiple resumes per job (e.g., v1, v2 iterations)?**
4. **Should there be a "diff view" in the UI showing exactly what changed from master to tailored resume?**
5. **What is your preferred local LLM model size/hardware constraint?** (This affects which Ollama model we recommend.)

---

*Plan Version: 1.0*
*Date: 2024-05-04*
