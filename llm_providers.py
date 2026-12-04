"""Fournisseurs compatibles avec l'API Chat Completions."""
from openai import BadRequestError, OpenAI


PROVIDERS = {
    "OpenAI": {
        "base_url": "https://api.openai.com/v1",
        "env_key": "OPENAI_API_KEY",
        "models": ("gpt-4o-mini", "gpt-6-luna", "gpt-4.1-mini"),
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

# Modèles arrêtés par le fournisseur : un réglage enregistré avec l'un d'eux est remplacé par le modèle par défaut
RETIRED_MODELS = frozenset({"gpt-4.1-nano"})


def create_client(provider: str, api_key: str) -> OpenAI:
    if provider not in PROVIDERS:
        raise ValueError(f"Fournisseur LLM inconnu : {provider}")
    if not api_key.strip():
        raise ValueError(f"Renseigne ta clé API {provider}.")
    return OpenAI(api_key=api_key.strip(), base_url=PROVIDERS[provider]["base_url"])


def chat_completion(client: OpenAI, **kwargs):
    """Appelle Chat Completions en adaptant les paramètres refusés par certains modèles.

    Les modèles récents (ex. gpt-6) exigent `max_completion_tokens` à la place de `max_tokens`
    et n'acceptent pas toujours `temperature`.
    """
    for _ in range(2):
        try:
            return client.chat.completions.create(**kwargs)
        except BadRequestError as exc:
            if exc.code not in ("unsupported_parameter", "unsupported_value") or exc.param not in kwargs:
                raise
            if exc.param == "max_tokens":
                kwargs["max_completion_tokens"] = kwargs.pop("max_tokens")
            elif exc.param == "temperature":
                del kwargs["temperature"]
            else:
                raise
    return client.chat.completions.create(**kwargs)
