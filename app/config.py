import os
from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    APP_NAME: str = "JD Resume Builder"
    DATA_DIR: str = "data"
    OUTPUT_DIR: str = "output"
    MODELS_DIR: str = "models"
    
    # Local LLM settings (replaces Ollama)
    LLM_REPO_ID: str = "Qwen/Qwen2.5-1.5B-Instruct-GGUF"
    LLM_FILENAME: str = "qwen2.5-1.5b-instruct-q4_k_m.gguf"
    LLM_N_CTX: int = 4096
    LLM_TEMPERATURE: float = 0.3
    LLM_MAX_TOKENS: int = 3000
    LLM_N_THREADS: int = -1  # -1 uses all available CPU cores
    
    MASTER_RESUME_PATH: str = "data/master_resume.md"
    APPLICATIONS_JSON_PATH: str = "data/applications.json"
    APPLICATIONS_CSV_PATH: str = "data/applications.csv"
    DEFAULT_OUTPUT_FORMATS: list = ["pdf", "docx", "html"]
    
    class Config:
        env_file = ".env"

settings = Settings()

# Auto-detect .json fallback if configured MD doesn't exist but .json does
if not os.path.exists(settings.MASTER_RESUME_PATH):
    json_path = settings.MASTER_RESUME_PATH.rsplit(".", 1)[0] + ".json"
    if os.path.exists(json_path):
        settings.MASTER_RESUME_PATH = json_path
