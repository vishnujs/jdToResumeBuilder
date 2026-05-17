import json
import os
from datetime import date
from unittest.mock import patch

import pytest

from app.models import ApplicationRecord


@pytest.fixture
def tmp_tracker(tmp_path):
    """Return an ApplicationTracker backed by a temp directory."""
    from app import config as _config
    original_json = _config.settings.APPLICATIONS_JSON_PATH
    original_csv = _config.settings.APPLICATIONS_CSV_PATH
    original_data = _config.settings.DATA_DIR

    _config.settings.APPLICATIONS_JSON_PATH = str(tmp_path / "applications.json")
    _config.settings.APPLICATIONS_CSV_PATH = str(tmp_path / "applications.csv")
    _config.settings.DATA_DIR = str(tmp_path)

    from app.tracker import ApplicationTracker
    t = ApplicationTracker()
    yield t

    _config.settings.APPLICATIONS_JSON_PATH = original_json
    _config.settings.APPLICATIONS_CSV_PATH = original_csv
    _config.settings.DATA_DIR = original_data


def _make_record(**kwargs) -> ApplicationRecord:
    defaults = dict(
        application_id="test-id-1",
        date_applied=date(2026, 1, 15),
        company_name="Acme Corp",
        job_title="Software Engineer",
        source_url="https://example.com/job/1",
        jd_summary="Build cool things",
        resume_file_path="resume.pdf",
        status="applied",
    )
    defaults.update(kwargs)
    return ApplicationRecord(**defaults)


def test_log_and_get(tmp_tracker):
    record = _make_record()
    tmp_tracker.log(record)
    result = tmp_tracker.get("test-id-1")
    assert result is not None
    assert result["company_name"] == "Acme Corp"


def test_list_all_empty(tmp_tracker):
    assert tmp_tracker.list_all() == []


def test_list_all_with_filter(tmp_tracker):
    tmp_tracker.log(_make_record(application_id="a1", status="applied"))
    tmp_tracker.log(_make_record(application_id="a2", status="interview", company_name="Beta Inc"))
    applied = tmp_tracker.list_all(status_filter="applied")
    assert len(applied) == 1
    assert applied[0]["application_id"] == "a1"


def test_list_all_search(tmp_tracker):
    tmp_tracker.log(_make_record(application_id="a1", company_name="Acme Corp"))
    tmp_tracker.log(_make_record(application_id="a2", company_name="Beta Inc"))
    results = tmp_tracker.list_all(search="beta")
    assert len(results) == 1
    assert results[0]["company_name"] == "Beta Inc"


def test_update_status(tmp_tracker):
    tmp_tracker.log(_make_record())
    success = tmp_tracker.update_status("test-id-1", "interview", notes="Phone screen scheduled")
    assert success is True
    record = tmp_tracker.get("test-id-1")
    assert record["status"] == "interview"
    assert record["notes"] == "Phone screen scheduled"


def test_update_status_not_found(tmp_tracker):
    assert tmp_tracker.update_status("nonexistent", "rejected") is False


def test_delete(tmp_tracker):
    tmp_tracker.log(_make_record())
    assert tmp_tracker.delete("test-id-1") is True
    assert tmp_tracker.get("test-id-1") is None


def test_delete_not_found(tmp_tracker):
    assert tmp_tracker.delete("nonexistent") is False


def test_get_stats(tmp_tracker):
    tmp_tracker.log(_make_record(application_id="a1", status="applied"))
    tmp_tracker.log(_make_record(application_id="a2", status="interview"))
    tmp_tracker.log(_make_record(application_id="a3", status="offer"))
    stats = tmp_tracker.get_stats()
    assert stats["total"] == 3
    assert stats["by_status"]["interview"] == 1
    assert stats["by_status"]["offer"] == 1
    assert stats["response_rate"] == pytest.approx(66.7, rel=0.01)


def test_atomic_write_on_delete(tmp_tracker):
    """Verify that the .tmp file is removed after a successful write."""
    tmp_tracker.log(_make_record())
    tmp_tracker.delete("test-id-1")
    tmp_file = tmp_tracker.json_path + ".tmp"
    assert not os.path.exists(tmp_file)
