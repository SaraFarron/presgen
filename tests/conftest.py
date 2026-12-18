import os

# Settings reads DATABASE_URL at import time. No test connects to it.
os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://app:app@localhost:5432/app")
os.environ.setdefault("AUTH_JWT_SECRET", "test-secret" * 4)  # module:auth
os.environ.setdefault("AUTH_PUBLIC_URL", "https://testserver")  # module:auth
os.environ.setdefault("LLM_BASE_URL", "https://llm.test/v1")  # module:presentations
os.environ.setdefault("LLM_API_KEY", "test-key")  # module:presentations
