from __future__ import annotations

import os
from pathlib import Path

import pytest

DEFAULT_STARTER = Path(__file__).resolve().parents[1] / "competition_data/extracted/AI_Robotix_Hackathon_Papers"
PROVIDER_VARS = ("NEURALWATT_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY", "ANTHROPIC_API_KEY")


@pytest.fixture(autouse=True)
def _no_live_llm(monkeypatch):
    """Tests are mocked: drop every provider key, stop `.env` from being loaded, and forget discovered models."""
    from reviewer.llm import reset_model_cache
    reset_model_cache()
    for k in list(os.environ):
        if k in PROVIDER_VARS or k.startswith(("REVIEWER_LLM_", "CHEAP_", "VISION_")):
            monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr("reviewer.llm.load_dotenv", lambda *a, **k: None)
    monkeypatch.setattr("reviewer.supervisor.load_dotenv", lambda *a, **k: None, raising=False)


@pytest.fixture(scope="session")
def starter_root() -> Path:
    root = Path(os.environ.get("REVIEWER_STARTER_COLLECTION", DEFAULT_STARTER))
    if not root.is_dir():
        pytest.skip(f"starter collection not found at {root}")
    return root


def find_paper(root: Path, needle: str) -> Path:
    """Test helper only: locate a starter paper folder by a name fragment."""
    hits = [p for p in root.iterdir() if p.is_dir() and needle.lower() in p.name.lower()]
    assert len(hits) == 1, f"expected one folder matching {needle!r}, found {hits}"
    return hits[0]
