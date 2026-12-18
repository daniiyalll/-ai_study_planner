"""Vercel serverless entry point.

Vercel's Python runtime looks for a WSGI ``app`` object in ``api/index.py``;
``vercel.json`` rewrites every path here so Flask handles all routing,
templates, and static files exactly as it does locally via ``run.py``.

Configuration comes from environment variables set in the Vercel project
(DATABASE_URL, SECRET_KEY, optional LLM_*). No .env file is used in
production and no secrets live in this repo.
"""
import os
import sys

# Make the project root importable regardless of the serverless cwd.
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app import create_app  # noqa: E402

app = create_app()
