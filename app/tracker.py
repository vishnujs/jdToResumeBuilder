import json
import csv
import logging
import os
import threading
from datetime import datetime
from typing import Optional
from app.models import ApplicationRecord
from app.config import settings

logger = logging.getLogger(__name__)


class ApplicationTracker:
    def __init__(self):
        self.json_path = settings.APPLICATIONS_JSON_PATH
        self.csv_path = settings.APPLICATIONS_CSV_PATH
        self._lock = threading.Lock()
        os.makedirs(settings.DATA_DIR, exist_ok=True)
        if not os.path.exists(self.json_path):
            with open(self.json_path, "w", encoding="utf-8") as f:
                json.dump([], f)

    def _load_all(self) -> list[dict]:
        with open(self.json_path, "r", encoding="utf-8") as f:
            return json.load(f)

    def _save_all(self, records: list[dict]):
        tmp_path = self.json_path + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(records, f, indent=2, default=str)
        os.replace(tmp_path, self.json_path)
        self._sync_csv(records)

    def _sync_csv(self, records: list[dict]):
        fieldnames = [
            "application_id", "date_applied", "company_name", "job_title",
            "job_id", "posted_date", "source_url", "jd_summary",
            "resume_file_path", "status", "notes", "created_at", "updated_at",
        ]
        with open(self.csv_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(records)

    def log(self, record: ApplicationRecord) -> str:
        with self._lock:
            records = self._load_all()
            records.append(record.model_dump())
            self._save_all(records)
        logger.info("Logged application %s for %s", record.application_id, record.company_name)
        return record.application_id

    def list_all(self, status_filter: Optional[str] = None, search: Optional[str] = None) -> list[dict]:
        records = self._load_all()
        if status_filter:
            records = [r for r in records if r.get("status") == status_filter]
        if search:
            search_lower = search.lower()
            records = [
                r for r in records
                if search_lower in r.get("company_name", "").lower()
                or search_lower in r.get("job_title", "").lower()
                or search_lower in r.get("notes", "").lower()
            ]
        return sorted(records, key=lambda x: x.get("date_applied", ""), reverse=True)

    def get(self, application_id: str) -> Optional[dict]:
        records = self._load_all()
        for r in records:
            if r.get("application_id") == application_id:
                return r
        return None

    def update_status(self, application_id: str, status: str, notes: Optional[str] = None) -> bool:
        with self._lock:
            records = self._load_all()
            for r in records:
                if r.get("application_id") == application_id:
                    r["status"] = status
                    if notes is not None:
                        r["notes"] = notes
                    r["updated_at"] = datetime.utcnow().isoformat()
                    self._save_all(records)
                    logger.info("Updated application %s status to %s", application_id, status)
                    return True
        return False

    def delete(self, application_id: str) -> bool:
        with self._lock:
            records = self._load_all()
            new_records = [r for r in records if r.get("application_id") != application_id]
            if len(new_records) != len(records):
                self._save_all(new_records)
                logger.info("Deleted application %s", application_id)
                return True
        return False

    def get_stats(self) -> dict:
        records = self._load_all()
        by_status: dict[str, int] = {}
        for r in records:
            s = r.get("status", "applied")
            by_status[s] = by_status.get(s, 0) + 1
        total = len(records)
        interview_plus = by_status.get("interview", 0) + by_status.get("offer", 0)
        response_rate = round(interview_plus / total * 100, 1) if total else 0.0
        return {
            "total": total,
            "by_status": by_status,
            "response_rate": response_rate,
        }


tracker = ApplicationTracker()
