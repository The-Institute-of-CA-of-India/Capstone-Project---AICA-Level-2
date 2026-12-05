"""Core analytical engine for the AI-Powered CFO Finance Control Tower.

Every module here is pure Python/pandas with ZERO Streamlit imports, by design:
it keeps the financial logic independently testable and reusable (e.g. from a
future FastAPI service or a notebook) without needing a running UI.
"""
