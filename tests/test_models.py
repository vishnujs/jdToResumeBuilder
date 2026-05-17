from app.models import ExperienceItem, MasterResume, PersonalInfo


def test_experience_end_date_defaults_to_none():
    exp = ExperienceItem(company="Acme", title="Engineer", start_date="2022-01")
    assert exp.end_date is None


def test_experience_end_date_can_be_set():
    exp = ExperienceItem(company="Acme", title="Engineer", start_date="2022-01", end_date="2024-06")
    assert exp.end_date == "2024-06"


def test_master_resume_roundtrip():
    resume = MasterResume(
        personal_info=PersonalInfo(name="Jane Doe", email="jane@example.com"),
        summary="Experienced engineer",
        skills=["Python", "FastAPI"],
    )
    dumped = resume.model_dump()
    restored = MasterResume.model_validate(dumped)
    assert restored.personal_info.name == "Jane Doe"
    assert restored.skills == ["Python", "FastAPI"]
    assert restored.experience == []
