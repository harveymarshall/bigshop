"""Backend application package."""

from __future__ import annotations

from pathlib import Path

from dotenv import load_dotenv


# Load local backend environment variables for dev and CLI runs.
load_dotenv(Path(__file__).resolve().parents[1] / ".env")

