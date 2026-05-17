import asyncio
import json
import logging
import logging.config
import os
import uuid
from contextlib import asynccontextmanager
from datetime import date
from typing import Optional

from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from app.models import JobPosting, MasterResume, ApplicationRecord, TailorRequest, StatusUpdateRequest
from app.tracker import tracker
from app.config import settings
from app import scraper as _scraper
from app.scraper import fetch_job_from_url
from app.resume_engine import generate_resume_files, load_master_resume
from app.md_parser import parse_markdown_resume
from app.analyzer import analyze_keyword_gap
from app import llm

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await _scraper.init_browser()
    yield
    await _scraper.close_browser()


app = FastAPI(title=settings.APP_NAME, lifespan=lifespan)

os.makedirs(settings.OUTPUT_DIR, exist_ok=True)

app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/")
async def root():
    return FileResponse("static/index.html")


# --- JD Endpoints ---

@app.post("/api/jd/from-text")
async def jd_from_text(data: dict):
    text = data.get("text", "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="JD text is required")
    lines = text.splitlines()
    title = data.get("job_title") or (lines[0][:200] if lines else "Unknown Title")
    company = data.get("company_name") or "Unknown Company"
    return JobPosting(
        source_url=data.get("source_url", "manual"),
        site_type="manual",
        job_title=title,
        company_name=company,
        description=text,
    )


@app.post("/api/jd/from-url")
async def jd_from_url(data: dict):
    url = data.get("url", "").strip()
    if not url:
        raise HTTPException(status_code=400, detail="URL is required")
    try:
        job = await fetch_job_from_url(url)
        return job
    except Exception as e:
        logger.error("Scraping failed for %s: %s", url, e, exc_info=True)
        raise HTTPException(status_code=500, detail=f"Scraping failed: {str(e)}")


# --- Resume Endpoints ---

@app.post("/api/resume/tailor")
async def tailor_resume(req: TailorRequest):
    if not llm.model_exists_locally():
        raise HTTPException(
            status_code=400,
            detail="LLM model not found. Please go to Settings and download the model first."
        )
    try:
        files = await generate_resume_files(req.job_posting, req.output_formats)
        return {"files": files}
    except FileNotFoundError as e:
        logger.error("Resume file not found: %s", e)
        raise HTTPException(status_code=400, detail=str(e))
    except RuntimeError as e:
        logger.error("LLM runtime error: %s", e, exc_info=True)
        raise HTTPException(status_code=503, detail=str(e))
    except Exception as e:
        logger.error("Resume generation failed: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail=f"Resume generation failed: {str(e)}")


@app.get("/api/resume/download/{filename}")
async def download_resume(filename: str):
    # Prevent path traversal: resolve and assert the path stays inside OUTPUT_DIR
    output_root = os.path.realpath(settings.OUTPUT_DIR)
    file_path = os.path.realpath(os.path.join(settings.OUTPUT_DIR, filename))
    if not file_path.startswith(output_root + os.sep):
        raise HTTPException(status_code=400, detail="Invalid filename")
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="File not found")
    return FileResponse(file_path)


# --- Master Resume Endpoints ---

@app.get("/api/master-resume")
async def get_master_resume():
    path = settings.MASTER_RESUME_PATH
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="Master resume not found")
    with open(path, "r", encoding="utf-8") as f:
        content = f.read()
    return {"content": content, "path": path}


@app.post("/api/master-resume")
async def save_master_resume(data: dict):
    content = data.get("content", "").strip()
    if not content:
        raise HTTPException(status_code=400, detail="content is required")
    path = settings.MASTER_RESUME_PATH
    # Validate: try parsing as JSON then Markdown
    is_json = path.lower().endswith(".json")
    if is_json:
        try:
            MasterResume.model_validate(json.loads(content))
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Invalid resume JSON: {e}")
    else:
        try:
            parse_markdown_resume(content)
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Failed to parse Markdown resume: {e}")
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    logger.info("Master resume saved to %s", path)
    return {"status": "saved", "path": path}


@app.post("/api/master-resume/upload")
async def upload_master_resume(file: UploadFile = File(...)):
    fname = file.filename or ""
    if not (fname.endswith(".md") or fname.endswith(".json")):
        raise HTTPException(status_code=400, detail="Only .md and .json files are supported")
    content = (await file.read()).decode("utf-8")
    if fname.endswith(".json"):
        try:
            MasterResume.model_validate(json.loads(content))
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Invalid JSON resume: {e}")
    else:
        try:
            parse_markdown_resume(content)
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Failed to parse Markdown resume: {e}")
    ext = ".json" if fname.endswith(".json") else ".md"
    base = settings.MASTER_RESUME_PATH.rsplit(".", 1)[0]
    save_path = base + ext
    with open(save_path, "w", encoding="utf-8") as f:
        f.write(content)
    settings.MASTER_RESUME_PATH = save_path
    logger.info("Master resume uploaded and saved to %s", save_path)
    return {"status": "uploaded", "path": save_path, "format": ext.lstrip(".")}


# --- Analysis Endpoints ---

@app.post("/api/analyze/gap")
async def analyze_gap(data: dict):
    jd_text = data.get("jd_text", "").strip()
    if not jd_text:
        raise HTTPException(status_code=400, detail="jd_text is required")
    try:
        master = load_master_resume()
    except FileNotFoundError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return analyze_keyword_gap(master, jd_text)


# --- Application Tracker Endpoints ---

@app.post("/api/applications")
async def create_application(record: ApplicationRecord):
    if not record.application_id:
        record.application_id = str(uuid.uuid4())
    tracker.log(record)
    return {"application_id": record.application_id, "status": "logged"}


@app.get("/api/applications/stats")
async def application_stats():
    return tracker.get_stats()


@app.get("/api/applications")
async def list_applications(
    status: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
):
    return tracker.list_all(status_filter=status, search=search)


@app.get("/api/applications/{application_id}")
async def get_application(application_id: str):
    record = tracker.get(application_id)
    if not record:
        raise HTTPException(status_code=404, detail="Application not found")
    return record


@app.put("/api/applications/{application_id}")
async def update_application(application_id: str, req: StatusUpdateRequest):
    success = tracker.update_status(application_id, req.status, req.notes)
    if not success:
        raise HTTPException(status_code=404, detail="Application not found")
    return {"status": "updated"}


@app.delete("/api/applications/{application_id}")
async def delete_application(application_id: str):
    success = tracker.delete(application_id)
    if not success:
        raise HTTPException(status_code=404, detail="Application not found")
    return {"status": "deleted"}


@app.get("/api/applications/export")
async def export_applications():
    if not os.path.exists(settings.APPLICATIONS_CSV_PATH):
        raise HTTPException(status_code=404, detail="No data to export")
    return FileResponse(
        settings.APPLICATIONS_CSV_PATH,
        media_type="text/csv",
        filename="applications.csv",
    )


# --- LLM Status Endpoints ---

@app.get("/api/model/info")
async def model_info():
    return llm.get_model_info()


@app.post("/api/model/download")
async def model_download():
    try:
        path = await asyncio.to_thread(
            llm.download_model,
            settings.LLM_REPO_ID,
            settings.LLM_FILENAME,
            settings.MODELS_DIR,
        )
        return {"status": "downloaded", "path": path}
    except Exception as e:
        logger.error("Model download failed: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail=f"Download failed: {str(e)}")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
