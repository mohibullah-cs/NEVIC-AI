import pytest

from nevic.config import Settings
from nevic.tools import load_tools

from .fake_groq import FakeGroq


@pytest.fixture(autouse=True)
def isolated_env(tmp_path, monkeypatch):
    """Keep tests away from your real .env, database and API keys."""
    monkeypatch.setattr("nevic.config.load_dotenv", lambda *a, **k: False)
    for name in ("GROQ_API_KEY", "TAVILY_API_KEY", "SEARCH_PROVIDER", "GROQ_MODEL", "GROQ_BASE_URL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("NEVIC_DATA_DIR", str(tmp_path))


@pytest.fixture
def tools():
    return load_tools()


@pytest.fixture
def groq():
    fake = FakeGroq()
    yield fake
    fake.close()


@pytest.fixture
def settings(groq, tmp_path):
    return Settings(groq_api_key="test-key", base_url=groq.url, data_dir=tmp_path)
