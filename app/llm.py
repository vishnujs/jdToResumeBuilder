import os
import asyncio
from typing import Optional
from huggingface_hub import hf_hub_download
from llama_cpp import Llama
from app.config import settings

_models_dir = settings.MODELS_DIR
os.makedirs(_models_dir, exist_ok=True)

_llm_instance: Optional[Llama] = None
_llm_lock = asyncio.Lock()

def get_model_path() -> str:
    return os.path.join(_models_dir, settings.LLM_FILENAME)

def model_exists_locally() -> bool:
    return os.path.exists(get_model_path())

def download_model(
    repo_id: str = None,
    filename: str = None,
    local_dir: str = None,
) -> str:
    """Download the GGUF model from HuggingFace if not present locally."""
    repo_id = repo_id or settings.LLM_REPO_ID
    filename = filename or settings.LLM_FILENAME
    local_dir = local_dir or _models_dir
    
    print(f"[LLM] Ensuring model is available: {repo_id}/{filename}")
    path = hf_hub_download(
        repo_id=repo_id,
        filename=filename,
        local_dir=local_dir,
        local_dir_use_symlinks=False,
    )
    print(f"[LLM] Model ready at: {path}")
    return path

def _load_llama_sync(model_path: str) -> Llama:
    n_threads = settings.LLM_N_THREADS if settings.LLM_N_THREADS > 0 else None
    return Llama(
        model_path=model_path,
        n_ctx=settings.LLM_N_CTX,
        verbose=False,
        n_threads=n_threads,
    )

async def load_model(force_reload: bool = False) -> Llama:
    global _llm_instance
    async with _llm_lock:
        if _llm_instance is not None and not force_reload:
            return _llm_instance
        
        model_path = get_model_path()
        if not os.path.exists(model_path):
            # Download synchronously (blocking) since this is a one-time setup
            model_path = await asyncio.to_thread(
                download_model,
                settings.LLM_REPO_ID,
                settings.LLM_FILENAME,
                _models_dir,
            )
        
        print(f"[LLM] Loading model into memory: {model_path}")
        _llm_instance = await asyncio.to_thread(_load_llama_sync, model_path)
        print("[LLM] Model loaded successfully.")
        return _llm_instance

def _format_qwen_prompt(system_message: str, user_message: str) -> str:
    """Format prompt for Qwen2.5 chat models."""
    return (
        f"<|im_start|>system\n{system_message}<|im_end|>\n"
        f"<|im_start|>user\n{user_message}<|im_end|>\n"
        f"<|im_start|>assistant\n"
    )

async def generate(
    user_prompt: str,
    system_prompt: str = "You are a helpful, precise assistant.",
    temperature: float = None,
    max_tokens: int = None,
) -> str:
    llm = await load_model()
    temperature = temperature if temperature is not None else settings.LLM_TEMPERATURE
    max_tokens = max_tokens if max_tokens is not None else settings.LLM_MAX_TOKENS
    
    prompt = _format_qwen_prompt(system_prompt, user_prompt)
    
    async with _llm_lock:
        result = await asyncio.to_thread(
            llm,
            prompt,
            temperature=temperature,
            max_tokens=max_tokens,
            stop=["<|im_end|>", "<|endoftext|>"],
        )
    
    return result["choices"][0]["text"].strip()

def get_model_info() -> dict:
    return {
        "repo_id": settings.LLM_REPO_ID,
        "filename": settings.LLM_FILENAME,
        "local_path": get_model_path(),
        "downloaded": model_exists_locally(),
        "context_length": settings.LLM_N_CTX,
        "temperature": settings.LLM_TEMPERATURE,
        "max_tokens": settings.LLM_MAX_TOKENS,
    }
