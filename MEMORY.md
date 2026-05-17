# MEMORY.md — Architecture & File Index

> **Purpose:** Living document tracking every module, its responsibilities, dependencies, and data flow. Update this when adding or removing files.

---

## Table of Contents

1. [Directory Structure](#directory-structure)
2. [Module Index](#module-index)
3. [Data Flow Diagrams](#data-flow-diagrams)
4. [API Endpoint Map](#api-endpoint-map)
5. [Configuration Reference](#configuration-reference)
6. [Dependency Graph](#dependency-graph)

---

## Directory Structure

```
jdToResumeBuilder/
│
├── app/                          # Python backend package
│   ├── __init__.py               # Package marker (empty)
│   ├── main.py                   # FastAPI app, all HTTP routes
│   ├── models.py                 # Pydantic data models (source of truth)
│   ├── config.py                 # Settings, env vars, path resolution
│   ├── tracker.py                # Application history CRUD + CSV sync
│   ├── scraper.py                # Playwright headless JD scraping
│   ├── parser.py                 # JD text cleaning & section extraction
│   ├── md_parser.py              # Markdown resume → MasterResume parser
│   ├── resume_engine.py          # LLM prompt builder + doc generation
│   ├── llm.py                    # Local LLM singleton (llama-cpp-python)
│   └── templates/
│       └── resume.html           # Jinja2 template for HTML/PDF resumes
│
├── static/                       # Frontend assets (no build step)
│   ├── index.html                # Single-page app shell
│   ├── style.css                 # Styles, responsive design
│   └── app.js                    # Frontend logic, API calls
│
├── data/                         # User data (gitignored in production)
│   ├── master_resume.json        # Sample JSON master resume
│   ├── master_resume.md          # Sample Markdown master resume
│   ├── applications.json         # Application log (auto-created)
│   └── applications.csv          # CSV mirror (auto-exported)
│
├── models/                       # Downloaded GGUF model files
│   └── (qwen2.5-1.5b-instruct-q4_k_m.gguf)
│
├── output/                       # Generated resumes
│   └── ({name}_{company}_{jobid}.pdf/.docx/.html)
│
├── tests/                        # (Reserved for future tests)
│
├── venv/                         # Python virtual environment
│
├── .env                          # Local environment overrides
├── requirements.txt              # Python dependencies
├── README.md                     # User-facing setup guide
├── PROJECT_PLAN.md               # Original project plan
├── CLAUDE.md                     # AI assistant context
├── AGENTS.md                     # Agent-specific conventions
└── MEMORY.md                     # This file
```

---

## Module Index

### `app/main.py`

**Responsibility:** FastAPI application entry point. Defines all REST API endpoints and wires together all other modules.

**Exports:** `app` (FastAPI instance)

**Depends on:**
- `app.models` — request/response schemas
- `app.config` — paths and settings
- `app.tracker` — application storage
- `app.scraper` — URL-based JD fetching
- `app.resume_engine` — resume generation pipeline
- `app.llm` — model status endpoints

**Endpoints defined:**
| Method | Path | Handler |
|--------|------|---------|
| GET | `/` | Serve `static/index.html` |
| POST | `/api/jd/from-text` | Parse pasted JD text |
| POST | `/api/jd/from-url` | Scrape JD from URL |
| POST | `/api/resume/tailor` | Generate tailored resume files |
| GET | `/api/resume/download/{filename}` | Download generated file |
| POST | `/api/applications` | Log new application |
| GET | `/api/applications` | List applications (with filters) |
| GET | `/api/applications/{id}` | Get single application |
| PUT | `/api/applications/{id}` | Update status/notes |
| DELETE | `/api/applications/{id}` | Delete application |
| GET | `/api/applications/export` | Download CSV export |
| GET | `/api/model/info` | Get model download status |
| POST | `/api/model/download` | Trigger model download |

**Key logic:**
- Pre-flight check in `/api/resume/tailor` ensures LLM model exists before generation.
- All errors return structured JSON with `detail` field.

---

### `app/models.py`

**Responsibility:** Single source of truth for all data structures. Uses Pydantic v2 for validation and serialization.

**Exports:**
- `PersonalInfo` — name, email, phone, location, links
- `ExperienceItem` — company, title, dates, highlights
- `EducationItem` — institution, degree, graduation date
- `ProjectItem` — name, description, URL
- `MasterResume` — aggregate of all resume sections
- `JobPosting` — scraped/pasted JD with metadata
- `ApplicationRecord` — logged job application
- `TailorRequest` — POST body for resume generation
- `StatusUpdateRequest` — PUT body for status changes

**Design notes:**
- All models use `BaseModel` with type hints.
- Optional fields use `Optional[...] = None`.
- `ApplicationRecord` includes `created_at` and `updated_at` timestamps.

**When to modify:** Any time the data schema changes (new fields, new models).

---

### `app/config.py`

**Responsibility:** Centralized configuration using `pydantic-settings`. Reads from environment variables and `.env` file. Auto-detects `.md` fallback for master resume.

**Exports:** `settings` (Settings instance)

**Key settings:**
| Setting | Default | Description |
|---------|---------|-------------|
| `DATA_DIR` | `data` | User data directory |
| `OUTPUT_DIR` | `output` | Generated resumes directory |
| `MODELS_DIR` | `models` | GGUF model storage |
| `LLM_REPO_ID` | `Qwen/Qwen2.5-1.5B-Instruct-GGUF` | HuggingFace repo |
| `LLM_FILENAME` | `qwen2.5-1.5b-instruct-q4_k_m.gguf` | Model filename |
| `LLM_N_CTX` | `4096` | Context window size |
| `LLM_TEMPERATURE` | `0.3` | Generation temperature |
| `LLM_MAX_TOKENS` | `3000` | Max output tokens |
| `LLM_N_THREADS` | `-1` | CPU threads (-1 = all) |
| `MASTER_RESUME_PATH` | `data/master_resume.json` | Master resume file |
| `APPLICATIONS_JSON_PATH` | `data/applications.json` | Tracker JSON file |
| `APPLICATIONS_CSV_PATH` | `data/applications.csv` | Tracker CSV export |
| `DEFAULT_OUTPUT_FORMATS` | `[pdf, docx, html]` | Default export formats |

**Auto-detection logic:**
If `MASTER_RESUME_PATH` doesn't exist on disk, the module checks for a `.md` variant and updates `settings.MASTER_RESUME_PATH` at import time.

---

### `app/tracker.py`

**Responsibility:** CRUD operations for application history. Uses JSON as primary storage with automatic CSV synchronization.

**Exports:** `tracker` (ApplicationTracker singleton)

**Key methods:**
| Method | Description |
|--------|-------------|
| `log(record)` | Append new application to JSON + CSV |
| `list_all(status_filter, search)` | Return filtered/sorted records |
| `get(application_id)` | Retrieve single record |
| `update_status(id, status, notes)` | Update status and sync |
| `delete(application_id)` | Remove record and sync |

**Storage format (JSON):**
```json
[
  {
    "application_id": "uuid",
    "date_applied": "2024-05-05",
    "company_name": "...",
    "job_title": "...",
    "job_id": "...",
    "posted_date": "...",
    "source_url": "...",
    "jd_summary": "...",
    "resume_file_path": "...",
    "status": "applied",
    "notes": "...",
    "created_at": "...",
    "updated_at": "..."
  }
]
```

**Design notes:**
- File is rewritten on every mutation (acceptable for small datasets).
- CSV is always kept in sync with JSON.
- Search filters by company, title, or notes (case-insensitive).

---

### `app/scraper.py`

**Responsibility:** Fetches job descriptions from URLs using Playwright headless browser. Supports site-specific extractors with generic fallback.

**Exports:** `fetch_job_from_url(url) -> JobPosting`

**Supported sites:**
| Site | Pattern | Extractor |
|------|---------|-----------|
| LinkedIn | `linkedin.com/jobs/view` | `extract_linkedin` |
| Indeed | `indeed.com/viewjob` | `extract_indeed` |
| Greenhouse | `boards.greenhouse.io` | `extract_greenhouse` |
| Lever | `jobs.lever.co` | `extract_lever` |
| Workday | `myworkdayjobs.com` | `extract_workday` |
| Generic | Any URL | `extract_generic` |

**Key functions:**
- `detect_site_type(url)` — regex-based site detection
- `fetch_html_with_playwright(url)` — launches headless Chromium, renders JS, returns HTML
- `extract_*` functions — BeautifulSoup-based DOM extraction per site

**Extraction targets:**
- `job_title` — h1/h2 or site-specific selectors
- `company_name` — company selectors or domain fallback
- `job_id` — regex from URL or DOM
- `posted_date` — date heuristic from text
- `location` — location selectors
- `description` — largest relevant text block (capped at 8000 chars)

**Playwright config:**
- Headless Chromium
- Realistic User-Agent
- 1280x800 viewport
- 15s navigation timeout + 2s wait for lazy content

---

### `app/parser.py`

**Responsibility:** Text-level processing of job descriptions after HTML extraction.

**Exports:**
- `clean_jd_text(raw_html) -> str` — strip HTML, normalize whitespace
- `structure_jd(text) -> dict` — heuristic section splitting

**JD sections detected:**
- `summary` — text before first recognized header
- `responsibilities` — "Responsibilities", "What You'll Do", "The Role"
- `requirements` — "Requirements", "Qualifications", "Must Have"
- `nice_to_have` — "Nice to Have", "Preferred", "Bonus"
- `full_text` — complete raw text

**Design notes:**
- Uses regex header matching (case-insensitive).
- Sections are approximate; meant for LLM prompt enrichment, not rigid parsing.

---

### `app/md_parser.py`

**Responsibility:** Convert a Markdown resume file into a structured `MasterResume` Pydantic model.

**Exports:** `parse_markdown_resume(text) -> MasterResume`

**Supported Markdown features:**
- **YAML frontmatter** — Optional `---` block for structured metadata
- **Headers** — `# Name`, `## Section`, `### Subsection`
- **Contact info** — Email, phone, LinkedIn, portfolio (auto-extracted from first lines)
- **Skills** — Comma-separated, pipe-separated, or bullet lists
- **Experience** — Three pattern formats:
  1. `### Title at Company (Dates)`
  2. `**Title** | Company | Dates`
  3. `Title - Company (Dates)`
- **Highlights** — `- bullet point` under experience entries
- **Education** — `Degree, Institution (Year)` or `Institution - Degree`
- **Projects** — `### Name` or `- **Name**: description` with URLs

**Key functions:**
- `_extract_yaml_frontmatter(text)` — parses optional YAML metadata
- `_find_section(text, *headers)` — extracts content between headers, respecting header levels
- `_parse_personal_info(text, frontmatter)` — name, email, phone, links
- `_parse_summary(text)` — Summary/Profile section
- `_parse_skills(text)` — skill list extraction
- `_parse_experience(text)` — job entries with highlights
- `_parse_education(text)` — degree entries
- `_parse_projects(text)` — project entries

**Design notes:**
- Heuristic-based; works best with standard resume markdown structure.
- If YAML frontmatter provides a field, it takes precedence over parsed text.

---

### `app/resume_engine.py`

**Responsibility:** End-to-end resume generation pipeline. Loads master resume, prompts LLM, validates output, renders documents.

**Exports:**
- `load_master_resume() -> MasterResume` — auto-detects JSON vs Markdown
- `tailor_resume_data(job_posting) -> MasterResume` — LLM-based tailoring
- `render_html(resume) -> str` — Jinja2 HTML rendering
- `save_html(html, path)` — write HTML file
- `save_pdf(html, path)` — WeasyPrint HTML→PDF
- `save_docx(resume, path)` — python-docx generation
- `generate_resume_files(job_posting, formats) -> list[dict]` — full pipeline

**Pipeline flow:**
```
load_master_resume()
    │
    ▼
build_prompt(master, job_posting)
    │  ├─ system prompt: "You are a professional resume writer..."
    │  └─ user prompt: master JSON + JD text
    ▼
llm.generate(system_prompt, user_prompt)
    │
    ▼
extract_json_from_text(raw_response)
    │  ├─ strip markdown fences
    │  ├─ try direct JSON parse
    │  └─ fallback: regex extract first JSON object
    ▼
MasterResume.model_validate(tailored_dict)
    │
    ▼
render_html(resume)  →  Jinja2 template
    │
    ├─ save_html()  →  .html
    ├─ save_pdf()   →  .pdf  (via WeasyPrint)
    └─ save_docx()  →  .docx (via python-docx)
```

**Prompt engineering:**
- System prompt strictly constrains the LLM: no hallucination, facts only from master resume, same JSON structure.
- JD text is truncated to 4000 chars to fit context window.
- Temperature 0.3 for deterministic output.

**Design notes:**
- `tailor_resume_data()` is async because `llm.generate()` is async.
- File naming: `{name}_{company}_{jobid}.{ext}` with special chars stripped.

---

### `app/llm.py`

**Responsibility:** Manages the local quantized LLM. Handles model download, loading into RAM, and thread-safe inference.

**Exports:**
- `load_model(force_reload=False) -> Llama` — lazy-load singleton
- `generate(user_prompt, system_prompt, temperature, max_tokens) -> str` — inference
- `get_model_info() -> dict` — status for frontend
- `model_exists_locally() -> bool` — check if GGUF is present
- `download_model(repo_id, filename, local_dir) -> str` — HuggingFace download

**Architecture:**
```
_global _llm_instance (Llama object)
      │
      └─ protected by asyncio.Lock()
            │
            ├─ load_model(): downloads if missing, loads into RAM
            └─ generate(): calls llm() inside thread pool
```

**Qwen chat format:**
```
<|im_start|>system
{system_prompt}<|im_end|>
<|im_start|>user
{user_prompt}<|im_end|>
<|im_start|>assistant
```

**Design notes:**
- Model is loaded once and cached for the process lifetime.
- Inference is CPU-bound, so it runs in `asyncio.to_thread()` to avoid blocking the event loop.
- Stop tokens: `<|im_end|>`, `<|endoftext|>`

---

### `app/templates/resume.html`

**Responsibility:** Jinja2 template for rendering a `MasterResume` into clean, printable HTML.

**Sections rendered:**
- Name (large heading)
- Contact line (email, phone, location, LinkedIn, portfolio)
- Summary paragraph
- Skills (tag pills)
- Experience (job title, company, dates, bullet highlights)
- Education (degree, institution, year)
- Projects (name, URL, description)

**Used for:** Both HTML export and PDF generation (via WeasyPrint).

---

### `static/index.html`

**Responsibility:** Single-page application shell with three tabs.

**Tabs:**
1. **New Application** — URL input, text paste, JD preview, resume generation, download, logging
2. **Application History** — Searchable table, status updates, CSV export
3. **Settings** — Model download status, master resume editor

**Key elements:**
- `jd-url`, `jd-text` — input fields
- `jd-preview` — extracted metadata display
- `resume-actions` — format checkboxes + generate button
- `download-area` — generated file links + log button
- `history-body` — dynamic application table

---

### `static/app.js`

**Responsibility:** All frontend logic. Pure vanilla JS, no frameworks.

**Key state:**
- `currentJob` — currently loaded JobPosting object
- `generatedFiles` — list of generated file metadata

**Key functions:**
| Function | Description |
|----------|-------------|
| `setJob(data)` | Populate JD preview, show resume actions |
| `showDownloads()` | Render download links |
| `loadHistory()` | Fetch and render application table |
| `renderHistory(records)` | Build table HTML with event handlers |
| `loadSettings()` | Fetch model info, populate editor |

**API calls:** All use `fetch()` with JSON payloads. No external libraries.

---

### `static/style.css`

**Responsibility:** Responsive CSS using CSS custom properties (variables).

**Design system:**
- `--bg: #f4f6f8` — page background
- `--card: #ffffff` — card surfaces
- `--text: #1f2937` — primary text
- `--muted: #6b7280` — secondary text
- `--primary: #2563eb` — buttons, active states
- `--success: #059669` — success messages
- `--danger: #dc2626` — error messages
- `--border: #e5e7eb` — borders
- `--radius: 8px` — corner radius
- `--shadow` — card shadows

**Responsive:** Mobile layout below 640px (stacks inline fields, toolbar).

---

## Data Flow Diagrams

### Flow 1: New Application (Paste Text)

```
User pastes JD ──► static/app.js ──► POST /api/jd/from-text
                                        │
                                        ▼
                                   app/main.py
                                        │
                                        ▼
                                   JobPosting model
                                        │
                                        ▼
                              User clicks "Generate"
                                        │
                                        ▼
                              POST /api/resume/tailor
                                        │
                                        ▼
                              app/resume_engine.py
                                        │
                    ┌───────────────────┼───────────────────┐
                    ▼                   ▼                   ▼
             load_master_resume()  build_prompt()   llm.generate()
                    │                   │                   │
                    │                   │                   ▼
                    │                   │            app/llm.py
                    │                   │            (llama-cpp)
                    │                   │                   │
                    │                   └─────────┬─────────┘
                    │                             ▼
                    │                  extract_json_from_text()
                    │                             │
                    │                             ▼
                    │                  MasterResume.model_validate()
                    │                             │
                    └─────────────────┬───────────┘
                                      ▼
                              render_html() ──► Jinja2 template
                                      │
                    ┌─────────────────┼─────────────────┐
                    ▼                 ▼                 ▼
                 .html              .pdf              .docx
              (save_html)      (WeasyPrint)      (python-docx)
                    │                 │                 │
                    └─────────────────┼─────────────────┘
                                      ▼
                              output/{filename}.{ext}
                                      │
                                      ▼
                              User downloads files
                                      │
                              User clicks "Log Application"
                                      │
                                      ▼
                              POST /api/applications
                                      │
                                      ▼
                              app/tracker.py
                                      │
                    ┌─────────────────┼─────────────────┐
                    ▼                 ▼                 ▼
              data/applications.json  +  data/applications.csv
```

### Flow 2: URL Scraping

```
User enters URL ──► static/app.js ──► POST /api/jd/from-url
                                          │
                                          ▼
                                     app/main.py
                                          │
                                          ▼
                                     app/scraper.py
                                          │
                          ┌───────────────┼───────────────┐
                          ▼               ▼               ▼
                   detect_site_type()  Playwright      BeautifulSoup
                          │            fetch_html         extractors
                          │               │               │
                          └───────────────┴───────────────┘
                                          │
                                          ▼
                                     JobPosting model
                                          │
                                          ▼
                                   (continues to Flow 1)
```

### Flow 3: Application History

```
User opens History tab ──► static/app.js ──► GET /api/applications
                                                  │
                                                  ▼
                                             app/main.py
                                                  │
                                                  ▼
                                             app/tracker.py
                                                  │
                                                  ▼
                                             data/applications.json
                                                  │
                                                  ▼
                                             Return JSON array
                                                  │
                                                  ▼
                                             static/app.js
                                             renderHistory()
                                                  │
                                                  ▼
                                             HTML table with:
                                             - Status dropdowns
                                             - Download links
                                             - Delete buttons
```

---

## API Endpoint Map

| Endpoint | Method | Body | Response | File |
|----------|--------|------|----------|------|
| `/` | GET | — | HTML | `app/main.py` |
| `/api/jd/from-text` | POST | `{"text": "...", "company_name": "..."}` | `JobPosting` | `app/main.py` |
| `/api/jd/from-url` | POST | `{"url": "..."}` | `JobPosting` | `app/main.py` |
| `/api/resume/tailor` | POST | `TailorRequest` | `{"files": [...]}` | `app/main.py` |
| `/api/resume/download/{fn}` | GET | — | File download | `app/main.py` |
| `/api/applications` | POST | `ApplicationRecord` | `{"application_id": "..."}` | `app/main.py` |
| `/api/applications` | GET | Query: `status`, `search` | `ApplicationRecord[]` | `app/main.py` |
| `/api/applications/{id}` | GET | — | `ApplicationRecord` | `app/main.py` |
| `/api/applications/{id}` | PUT | `StatusUpdateRequest` | `{"status": "updated"}` | `app/main.py` |
| `/api/applications/{id}` | DELETE | — | `{"status": "deleted"}` | `app/main.py` |
| `/api/applications/export` | GET | — | CSV file | `app/main.py` |
| `/api/model/info` | GET | — | Model metadata | `app/main.py` |
| `/api/model/download` | POST | — | `{"status": "downloaded"}` | `app/main.py` |

---

## Configuration Reference

### Environment Variables (`.env`)

```env
# LLM Configuration
LLM_REPO_ID=Qwen/Qwen2.5-1.5B-Instruct-GGUF
LLM_FILENAME=qwen2.5-1.5b-instruct-q4_k_m.gguf
LLM_N_CTX=4096
LLM_TEMPERATURE=0.3
LLM_MAX_TOKENS=3000
LLM_N_THREADS=-1

# Paths
MASTER_RESUME_PATH=data/master_resume.json
APPLICATIONS_JSON_PATH=data/applications.json
APPLICATIONS_CSV_PATH=data/applications.csv
DATA_DIR=data
OUTPUT_DIR=output
MODELS_DIR=models

# App
DEFAULT_OUTPUT_FORMATS=["pdf","docx","html"]
```

### File Locations

| File Type | Default Path | Override Via |
|-----------|-------------|--------------|
| Master resume | `data/master_resume.json` or `.md` | `MASTER_RESUME_PATH` |
| Application log | `data/applications.json` | `APPLICATIONS_JSON_PATH` |
| CSV export | `data/applications.csv` | `APPLICATIONS_CSV_PATH` |
| GGUF model | `models/*.gguf` | `MODELS_DIR` + `LLM_FILENAME` |
| Generated resumes | `output/*.{pdf,docx,html}` | `OUTPUT_DIR` |

---

## Dependency Graph

```
app/main.py
├── app/models.py
├── app/config.py
├── app/tracker.py
│   └── app/config.py
├── app/scraper.py
│   └── app/models.py
├── app/resume_engine.py
│   ├── app/models.py
│   ├── app/config.py
│   ├── app/llm.py
│   │   ├── app/config.py
│   │   └── llama_cpp (external)
│   └── app/md_parser.py
│       ├── app/models.py
│       └── yaml (stdlib)
├── app/llm.py
│   └── app/config.py
└── app/parser.py

static/app.js
└── (no JS dependencies; uses browser fetch API)
```

---

## Changelog

| Date | Change | Files |
|------|--------|-------|
| 2024-05-05 | Initial scaffold | All |
| 2024-05-05 | Add Playwright scraper | `app/scraper.py` |
| 2024-05-05 | Replace Ollama with embedded LLM | `app/llm.py`, `app/config.py`, `app/resume_engine.py` |
| 2024-05-05 | Add Markdown resume support | `app/md_parser.py`, `data/master_resume.md` |
| 2024-05-05 | Add project documentation | `CLAUDE.md`, `AGENTS.md`, `MEMORY.md` |

---

*This document should be updated whenever files are added, removed, or significantly restructured.*
