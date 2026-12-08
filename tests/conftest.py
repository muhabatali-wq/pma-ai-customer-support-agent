"""Hermetic test setup: no Gemini, PostgreSQL or SMTP is ever contacted."""
import os
import sys
import types
from pathlib import Path

# Never read a developer's real .env: tests must not pick up real keys,
# database URLs or Gmail settings. Must run before the app modules import.
import dotenv  # noqa: E402

dotenv.load_dotenv = lambda *args, **kwargs: False

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Dummy values only. Real keys are never needed or read in tests.
os.environ["GEMINI_API_KEY"] = "test-key-not-real"
os.environ.pop("DATABASE_URL", None)
for name in ("GMAIL_SENDER", "GMAIL_APP_PASSWORD", "NOTIFICATION_EMAIL"):
    os.environ.pop(name, None)

# psycopg stub: connecting would fail loudly if a test ever reached it.
psycopg_stub = types.ModuleType("psycopg")


def _blocked_connect(*args, **kwargs):
    raise AssertionError("Tests must never open a real database connection.")


psycopg_stub.connect = _blocked_connect
sys.modules["psycopg"] = psycopg_stub

# google.genai stub
import google as google_pkg  # real namespace package (protobuf lives here)

genai_stub = types.ModuleType("google.genai")
types_stub = types.ModuleType("google.genai.types")


class _Config:
    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)


class _FakeModels:
    def __init__(self, owner):
        self.owner = owner

    def generate_content(self, model, contents, config=None):
        self.owner.calls.append(
            {"model": model, "contents": contents, "config": config}
        )
        result = self.owner.next_result
        if isinstance(result, Exception):
            raise result
        return types.SimpleNamespace(text=result)


class FakeClient:
    instances = []

    def __init__(self, api_key=None, http_options=None):
        self.api_key = api_key
        self.http_options = http_options
        self.calls = []
        self.next_result = "OK"
        self.models = _FakeModels(self)
        FakeClient.instances.append(self)


types_stub.GenerateContentConfig = _Config
types_stub.HttpOptions = _Config
genai_stub.Client = FakeClient
genai_stub.types = types_stub
google_pkg.genai = genai_stub
sys.modules["google.genai"] = genai_stub
sys.modules["google.genai.types"] = types_stub
