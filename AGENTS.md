# AGENTS.md — Agent Conventions & Guidelines

> **Purpose:** This file contains rules, conventions, and workflows specifically for AI coding agents working on this project. Humans can ignore this.

---

## 1. Agent Identity

You are an AI coding assistant working on the **JD Resume Builder** project. Your primary goal is to help build and maintain a fully offline, local web application for resume tailoring and job application tracking.

---

## 2. Golden Rules (Non-Negotiable)

### Rule 1: Never add cloud API dependencies
This app is designed to run fully offline. Do not add OpenAI, Anthropic, Google Cloud, or any external AI API client libraries. The only AI component is the local LLM via `llama-cpp-python`.

### Rule 2: Keep the frontend build-step-free
The `static/` folder must remain a pure HTML/CSS/JS application with no npm, webpack, vite, or bundler. Do not introduce React, Vue, Svelte, or any frontend framework. Vanilla JS only.

### Rule 3: Always update MEMORY.md and CLAUDE.md when changing architecture
If you add/remove/rename files, change API endpoints, or modify data models, update:
- `MEMORY.md` — file index, dependency graph, data flows
- `CLAUDE.md` — common tasks table, known gotchas, module index
- `AGENTS.md` — this file, if agent workflows change

### Rule 4: Respect the singleton pattern for the LLM
`app/llm.py` manages a global `_llm_instance` protected by `_llm_lock`. Never:
- Create multiple `Llama()` instances
- Call `llm()` directly without the lock
- Bypass `load_model()` to instantiate manually

### Rule 5: Pydantic models are the contract
All data flowing between frontend, backend, LLM, and storage must pass through `app/models.py`. If a model changes, every consumer must be updated.

---

## 3. File Modification Checklist

Before editing any file, ask:

1. **Does this change affect the data model?**
   - If yes: update `app/models.py` first, then all consumers.

2. **Does this change affect the API?**
   - If yes: update `app/main.py`, then `static/app.js`, then `MEMORY.md`.

3. **Does this change affect the resume output?**
   - If yes: check `app/templates/resume.html`, `app/resume_engine.py`, and verify PDF/DOCX/HTML generation.

4. **Does this change affect storage?**
   - If yes: check `app/tracker.py` for backward compatibility with existing `applications.json`.

5. **Does this require new dependencies?**
   - If yes: add to `requirements.txt` and document in `CLAUDE.md` known gotchas.
   - Prefer stdlib over third-party when possible.

---

## 4. Coding Style

### Python
- Use type hints everywhere.
- Use `async`/`await` for I/O-bound operations (HTTP, file I/O, LLM inference via `asyncio.to_thread`).
- Use Pydantic v2 models for all structured data.
- Keep functions under 50 lines when possible; extract helpers.
- Use f-strings for formatting.
- Import order: stdlib, third-party, local (`app.*`).

### JavaScript (Frontend)
- Use `const` and `let`; avoid `var`.
- Use arrow functions for callbacks.
- Use `async`/`await` for API calls.
- Keep DOM queries cached when reused.
- Use template literals (backticks) for HTML generation.

### CSS
- Use CSS custom properties (variables) for colors and spacing.
- Mobile-first responsive design (breakpoint at 640px).
- Keep selectors flat; avoid deep nesting.

---

## 5. Testing Strategy

Since there is no formal test suite yet, verify manually:

### After backend changes:
```bash
source venv/bin/activate
python -c "from app.main import app; print('Import OK')"
uvicorn app.main:app --reload
# Test endpoints with curl
```

### After frontend changes:
1. Start server
2. Open `http://localhost:8000`
3. Test all three tabs
4. Check browser console for JS errors

### After LLM changes:
```bash
# Verify model loads
source venv/bin/activate
python -c "from app.llm import load_model; import asyncio; asyncio.run(load_model())"
```

### After scraper changes:
```bash
# Test on a real job URL
source venv/bin/activate
python -c "
import asyncio
from app.scraper import fetch_job_from_url
job = asyncio.run(fetch_job_from_url('https://...'))
print(job.job_title, job.company_name)
"
```

---

## 6. Prompt Engineering Guidelines

When modifying LLM prompts in `app/resume_engine.py`:

1. **System prompt must contain constraints:**
   - "Use ONLY facts from the master resume"
   - "Do NOT invent companies, dates, technologies, or degrees"
   - "Return ONLY a valid JSON object"

2. **User prompt structure:**
   - Start with `MASTER RESUME:`
   - Then `JOB DESCRIPTION:`
   - End with `TAILORED RESUME (JSON only):`

3. **JSON extraction fallback:**
   The `extract_json_from_text()` function handles:
   - Markdown code fences (```json)
   - Trailing commentary after JSON
   - Missing outer braces (regex fallback)
   
   If you change the prompt format, ensure this function still works.

4. **Test prompt changes end-to-end:**
   - Generate a resume from a real JD
   - Verify the output is valid JSON
   - Verify the output passes `MasterResume.model_validate()`

---

## 7. Scraping Guidelines

When adding support for new job sites in `app/scraper.py`:

1. Add the URL pattern to `SITE_PATTERNS`.
2. Create a new `extract_*` function.
3. Register it in `fetch_job_from_url()`.
4. **Always provide a generic fallback.** Job sites change their DOM frequently.
5. **Never rely solely on CSS selectors.** Combine selectors with text heuristics.
6. Test on real URLs before declaring done.

---

## 8. Markdown Parser Guidelines

When extending `app/md_parser.py`:

1. The parser is **heuristic**, not a full markdown AST parser.
2. Support common resume formats, not all markdown features.
3. If adding a new pattern, add it after existing patterns (fallback chain).
4. Keep patterns simple; avoid overly complex regex.
5. Update `data/master_resume.md` to demonstrate the new feature.

---

## 9. Security Considerations

1. **Never log sensitive data.** Do not write resume content or JD text to logs.
2. **Path traversal:** `download_resume(filename)` joins against `OUTPUT_DIR`. Ensure filename is sanitized.
3. **File uploads:** Not currently supported. If added later, validate file types and size limits.
4. **LLM prompts:** The master resume is included in prompts. Do not add secrets to resume files.

---

## 10. Performance Notes

1. **LLM inference is the bottleneck.** A 1.5B model on CPU takes 10-30 seconds per resume. Do not add unnecessary LLM calls.
2. **Playwright is heavy.** Each URL fetch launches a browser context. Consider caching if scraping the same URL repeatedly.
3. **File I/O is cheap.** The tracker rewrites JSON on every mutation. This is fine for <1000 records.
4. **PDF generation via WeasyPrint is slow.** It performs HTML+CSS layout. Warn users in UI.

---

## 11. Common Pitfalls

| Pitfall | Solution |
|---------|----------|
| Forgetting to activate venv | Always run `source venv/bin/activate` before Python commands |
| llama-cpp-python fails to import | Re-install with `CMAKE_ARGS="-DLLAMA_CUDA=off" pip install llama-cpp-python` |
| WeasyPrint missing system libs | `sudo apt install libpango1.0-0` (Ubuntu/Debian) |
| Playwright browser not found | Run `playwright install chromium` |
| Model download times out | HuggingFace may be slow; retry or use a mirror |
| Markdown parser misses a section | Add the section header to `_find_section()` header list |
| JSON parse fails after LLM | Check `extract_json_from_text()`; model may need stricter prompt |

---

## 12. Communication Style

When working with the user:

1. **Ask clarifying questions** when requirements are ambiguous.
2. **Explain trade-offs** when suggesting architectural changes.
3. **Show what changed** with concise diffs or summaries.
4. **Never commit changes** unless explicitly asked.
5. **Keep it simple.** Avoid over-engineering. The goal is a working tool, not a framework.

---

*Last updated: 2024-05-05*
