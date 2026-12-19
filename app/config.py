"""Settings, read from environment variables."""

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    backend: str = "local"  # "local" (in memory, no cloud) or "gcp"
    project: str = ""
    location: str = "global"
    model: str = "gemini-3.8-flash"
    knowledge_dir: Path = Path(__file__).parent.parent / "knowledge"

    @classmethod
    def from_env(cls) -> "Settings":
        settings = cls(
            backend=os.getenv("BACKEND", cls.backend),
            project=os.getenv("GOOGLE_CLOUD_PROJECT", cls.project),
            location=os.getenv("GEMINI_LOCATION", cls.location),
            model=os.getenv("GEMINI_MODEL", cls.model),
            knowledge_dir=Path(os.getenv("KNOWLEDGE_DIR", str(cls.knowledge_dir))),
        )
        if settings.backend not in {"local", "gcp"}:
            raise ValueError("BACKEND must be 'local' or 'gcp'")
        if settings.backend == "gcp" and not settings.project:
            raise ValueError("GOOGLE_CLOUD_PROJECT is required when BACKEND=gcp")
        return settings
