# CLAUDE.md — Project Context for AI Assistants

> **Purpose:** This file gives Claude (and other AI coding assistants) the context needed to work effectively on this codebase. Read this before making any changes.

---

## 1. Project Identity

**Name:** JD Resume Builder  
**Type:** Local web application (FastAPI backend + vanilla JS frontend)  
**Goal:** Help users tailor their resumes to specific job descriptions using a local LLM, and track job applications in a JSON/CSV log.

---

## 2. Core Design Philosophy

- **Fully self-contained:** No external AI APIs. Uses an embedded small LLM (llama-cpp-python + Qwen2.5 GGUF).
- **Privacy-first:** All data stays on the user's machine.
- **Simple over clever:** Vanilla JS frontend, no build step, no React/Vue.
- **Minimal dependencies:** Only use libraries when they solve a real problem.
- **Dual-format support:** Master resume accepts both JSON and Markdown.

---

## 3. Architecture at a Glance

```
Browser (Vanilla JS)  ←HTTP→  FastAPI (Python)
                                    │
            ┌─────────────┬─────────┼─────────┬──────────────┐
            ▼             ▼         ▼         ▼              ▼
      Playwright    llama.cpp   Jinja2    JSON/CSV      WeasyPrint/
      (scraper)     (local LLM) (templates) (tracker)   python-docx
```

---

## 4. Tech Stack & Key Dependencies

| Layer | Tech | Version Notes |
|-------|------|---------------|
| Backend | FastAPI + Uvicorn | Async-first |
| Frontend | Vanilla JS + CSS | No build step |
| Scraping | Playwright (Chromium) | Headless, JS-rendered pages |
| Local LLM | llama-cpp-python | Loads Qwen2.5-1.5B-Instruct-GGUF |
| Model Download | huggingface_hub | Downloads GGUF from HuggingFace |
| Templates | Jinja2 | HTML resume template |
| PDF | WeasyPrint | HTML → PDF |
| DOCX | python-docx | Programmatic Word generation |
| Parsing | BeautifulSoup4 + lxml | HTML scraping fallback |
| Config | pydantic-settings | `.env` file support |

---

## 5. Critical Rules When Modifying Code

### 5.1 Never break offline capability
The app must work without internet after the model is downloaded. Do not add cloud API dependencies.

### 5.2 Keep the frontend dependency-free
Do not add npm/webpack/React/Vue. Use vanilla JS and plain CSS. The `static/` folder has no build step.

### 5.3 Pydantic models are the source of truth
All data structures go through `app/models.py`. If you change a model, update:
- `app/resume_engine.py` (prompt building)
- `app/md_parser.py` (markdown parsing)
- `app/tracker.py` (serialization)
- Frontend JS (API consumption)

### 5.4 The LLM prompt is fragile
The resume tailoring relies on strict JSON output from the LLM. If you modify the prompt in `resume_engine.py`:
- Always include the "NO HALLUCINATION" system prompt constraint.
- Always test with a real job description to verify JSON parseability.
- The `extract_json_from_text()` function handles markdown fences, but prefer clean JSON.

### 5.5 Thread safety for the LLM
`app/llm.py` uses a global singleton `_llm_instance` protected by `asyncio.Lock()`. Never bypass the lock.

### 5.6 File paths are configurable
Never hardcode `data/`, `output/`, or `models/`. Use `app.config.settings`.

---

## 6. Common Tasks & Where to Look

| Task | Files to Edit |
|------|---------------|
| Add a new API endpoint | `app/main.py` |
| Change data models | `app/models.py` → then all consumers |
| Change resume template | `app/templates/resume.html` |
| Change frontend UI | `static/index.html`, `static/style.css`, `static/app.js` |
| Add job site scraper support | `app/scraper.py` (add to `SITE_PATTERNS` and extractors) |
| Change LLM model | `.env` or `app/config.py` |
| Change prompt strategy | `app/resume_engine.py` |
| Add markdown section parser | `app/md_parser.py` |
| Fix tracker storage | `app/tracker.py` |

---

## 7. Environment Variables

All settings live in `app/config.py` and can be overridden via `.env`:

```env
LLM_REPO_ID=Qwen/Qwen2.5-1.5B-Instruct-GGUF
LLM_FILENAME=qwen2.5-1.5b-instruct-q4_k_m.gguf
LLM_N_CTX=4096
LLM_TEMPERATURE=0.3
LLM_MAX_TOKENS=3000
LLM_N_THREADS=-1
MASTER_RESUME_PATH=data/master_resume.json
```

---

## 8. Testing Checklist for Changes

Before declaring a feature done, verify:

- [ ] `python -c "from app.main import app; print('OK')"` imports cleanly
- [ ] `uvicorn app.main:app` starts without errors
- [ ] Frontend tabs (New Application, History, Settings) render correctly
- [ ] If you touched the LLM: model loads and generates text
- [ ] If you touched the scraper: Playwright fetch works on a test URL
- [ ] If you touched the tracker: JSON and CSV files update correctly
- [ ] If you touched the resume engine: HTML, PDF, and DOCX all generate

---

## 9. Known Gotchas

1. **llama-cpp-python compilation:** On some systems, `pip install` compiles from source and takes 5-10 minutes. Be patient.
2. **WeasyPrint system deps:** May need `apt install libpango1.0-0` on Ubuntu/Debian.
3. **Playwright browsers:** Must run `playwright install chromium` after `pip install`.
4. **Model download:** First run downloads ~1.5GB. The app shows a clear error if the model is missing.
5. **Markdown parsing is heuristic:** The `md_parser.py` uses regex patterns. Edge-case resumes may need parser tweaks.

---

## 10. Project History (Memory)

- **v0.1** — Initial scaffolding: FastAPI skeleton, tracker, frontend shell
- **v0.2** — Added Playwright scraper with site-specific extractors (LinkedIn, Indeed, Greenhouse, Lever, Workday)
- **v0.3** — Replaced Ollama with embedded llama-cpp-python + Qwen2.5 GGUF for fully offline operation
- **v0.4** — Added Markdown master resume support alongside JSON

---

*Last updated: 2024-05-05*
