# JD Resume Builder

A fully self-contained local web application that tailors your resume to a job description using an **embedded small LLM** (Qwen2.5 via llama.cpp), and tracks your job applications in JSON/CSV.

## Features

- **Job Description Input**: Paste text or provide a URL (scraped via Playwright).
- **Resume Tailoring**: Uses a **local quantized LLM** (Qwen2.5 1.5B) to rephrase and emphasize relevant experience. No external AI service required.
- **Multi-format Export**: Generates PDF, DOCX, and HTML from your master resume.
- **Application Tracker**: Maintains a log of every job application with metadata and generated resume links.
- **Fully Offline**: Once the model is downloaded, everything runs locally without internet.

## Tech Stack

| Component | Technology |
|-----------|-----------|
| Backend | FastAPI (Python) |
| Web Scraper | Playwright (headless Chromium) |
| Local LLM | llama-cpp-python + Qwen2.5-1.5B-Instruct-GGUF |
| Resume Templates | Jinja2 → HTML → PDF/DOCX |
| Storage | JSON + CSV |

## Prerequisites

1. **Python 3.10+**
2. **Playwright browsers** installed
3. **~2GB free disk space** for the model file
4. **~4GB RAM** recommended (works on CPU, no GPU required)

## Setup

```bash
# Create a virtual environment (recommended)
python3 -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Install Playwright browser
playwright install chromium
```

## Running the App

```bash
source venv/bin/activate
uvicorn app.main:app --reload
```

Then open [http://localhost:8000](http://localhost:8000) in your browser.

### First Run: Download the Model

On first use, go to the **Settings** tab and click **Download / Verify Model**. This downloads ~1.5GB from HuggingFace. The model is saved locally in the `models/` folder and reused forever.

Alternatively, the model auto-downloads on the first resume generation.

### Customizing the Model

You can change the model via environment variables in a `.env` file:

```env
LLM_REPO_ID=Qwen/Qwen2.5-1.5B-Instruct-GGUF
LLM_FILENAME=qwen2.5-1.5b-instruct-q4_k_m.gguf
LLM_N_CTX=4096
LLM_N_THREADS=4
```

Or use a different model entirely (any GGUF from HuggingFace):

```env
LLM_REPO_ID=bartowski/Phi-3.5-mini-instruct-GGUF
LLM_FILENAME=Phi-3.5-mini-instruct-Q4_K_M.gguf
```

## Master Resume Format

The app accepts your master resume in **both JSON and Markdown** formats:

- **JSON**: Structured data file (`data/master_resume.json`). Best for precise control.
- **Markdown**: Human-readable text file (`data/master_resume.md`). Best for easy editing.

The app auto-detects the format by file extension. If the configured JSON path doesn't exist but a `.md` file with the same base name does, it automatically falls back to Markdown.

### Supported Markdown Structure

```markdown
# Your Name

email@example.com | +1-555-0199 | Location
[LinkedIn](https://linkedin.com/in/you) | [Portfolio](https://you.dev)

## Summary

Your professional summary paragraph...

## Skills

Python, FastAPI, PostgreSQL, Docker, AWS, ...

## Experience

### Job Title at Company Name (2020 - Present)
Location

- Built something amazing
- Improved performance by 50%

### Another Role at AnotherCo (2018 - 2020)

- Led a team of 5 engineers
- Shipped v2.0 product

## Education

B.S. Computer Science, University Name (2018)

## Projects

### Cool Project Name
Description of the project. https://github.com/you/project
```

## Project Structure

```
jdToResumeBuilder/
├── app/
│   ├── main.py              # FastAPI routes
│   ├── models.py            # Pydantic data models
│   ├── config.py            # Settings
│   ├── tracker.py           # Application history JSON/CSV storage
│   ├── scraper.py           # Playwright-based JD scraper
│   ├── parser.py            # JD text processing
│   ├── md_parser.py         # Markdown resume parser
│   ├── resume_engine.py     # LLM prompting & resume generation
│   ├── llm.py               # Local LLM loader & inference
│   └── templates/
│       └── resume.html      # Jinja2 resume template
├── static/                  # Frontend UI
├── data/
│   ├── master_resume.json   # Your master resume (JSON)
│   ├── master_resume.md     # Your master resume (Markdown)
│   ├── applications.json    # Application log
│   └── applications.csv     # Auto-exported CSV
├── models/                  # Downloaded GGUF models
├── output/                  # Generated resumes
└── requirements.txt
```

## Usage Flow

1. Open the app in your browser.
2. Go to **New Application**.
3. Paste a job description (or URL once scraping is ready).
4. Review extracted details.
5. Click **Generate Tailored Resume**. (First time will download the model.)
6. Download your resume in preferred formats.
7. Click **Log Application** to save it to your history.
8. Go to **Application History** to track statuses and export to CSV.

## License

MIT
