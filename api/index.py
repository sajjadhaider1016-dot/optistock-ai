"""Vercel serverless entry point for the FastAPI backend."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "backend"))
os.environ.setdefault("MPLCONFIGDIR", "/tmp/matplotlib")

from app.main import app  # noqa: E402,F401
