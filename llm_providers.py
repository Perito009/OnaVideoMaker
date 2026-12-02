"""Fournisseurs compatibles avec l'API Chat Completions."""
from openai import OpenAI


PROVIDERS = {
    "OpenAI": {
        "base_url": "https://api.openai.com/v1",
        "env_key": "OPENAI_API_KEY",
        "models": ("gpt-4o-mini", "gpt-4.1-mini", "gpt-4.1-nano"),
    },
    "Groq": {
        "base_url": "https://api.groq.com/openai/v1",
        "env_key": "GROQ_API_KEY",
        "models": ("llama-3.3-70b-versatile", "llama-3.1-8b-instant", "openai/gpt-oss-20b"),
    },
    "Mistral AI": {
        "base_url": "https://api.mistral.ai/v1",
        "env_key": "MISTRAL_API_KEY",
        "models": ("mistral-small-latest", "mistral-large-latest"),
    },
    "Google Gemini": {
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
        "env_key": "GEMINI_API_KEY",
        "models": ("gemini-2.5-flash", "gemini-2.5-flash-lite"),
    },
    "DeepSeek": {
        "base_url": "https://api.deepseek.com",
        "env_key": "DEEPSEEK_API_KEY",
        "models": ("deepseek-flash", "deepseek-v4-pro"),
    },
}


def create_client(provider: str, api_key: str) -> OpenAI:
    if provider not in PROVIDERS:
        raise ValueError(f"Fournisseur LLM inconnu : {provider}")
    if not api_key.strip():
        raise ValueError(f"Renseigne ta clé API {provider}.")
    return OpenAI(api_key=api_key.strip(), base_url=PROVIDERS[provider]["base_url"])
