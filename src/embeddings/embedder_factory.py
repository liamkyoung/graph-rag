"""Factory: returns embedder based on EMBED_PROVIDER env var."""
from config.settings import settings
from .base_embedder import BaseEmbedder


def get_embedder() -> BaseEmbedder:
    provider = settings.embed_provider.lower()
    if provider == "graphcodebert":
        from .hf_embedder import HFEmbedder
        return HFEmbedder()
    # Default: Ollama
    from .ollama_embedder import OllamaEmbedder
    return OllamaEmbedder()
