"""Read only the desktop project's local environment and optional legacy mail file."""

import json
import os
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parent.parent
LOCAL = dotenv_values(ROOT / ".env", encoding="utf-8-sig", interpolate=False)
MAIL_KEYS = ("MAIL_HOST", "MAIL_PORT", "MAIL_USER", "MAIL_PASS", "SENDER", "RECEIVERS")


def setting(name, default=""):
    """Resolve non-secret desktop settings without exporting the .env to subprocesses."""
    return os.environ.get(name, LOCAL.get(name) or default)


def get_data_dir():
    """Use an explicit data path when configured, otherwise keep data in the project."""
    explicit = setting("DATA_DIR").strip()
    return Path(explicit).expanduser().resolve() if explicit else ROOT / "data"


def load_config():
    """Select one complete mail source. Never mix hosts, credentials or recipients."""
    path = get_data_dir() / "config.json"
    try:
        saved = json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        saved = {}
    except (OSError, ValueError, RecursionError):
        return {"email": {}}
    if not isinstance(saved, dict):
        return {"email": {}}
    if "email" in saved:
        mail = saved["email"]
        return {"email": mail if isinstance(mail, dict) else {}}
    source = os.environ if any(k in os.environ for k in MAIL_KEYS) else LOCAL
    return {"email": {k.lower(): source.get(k, "") for k in MAIL_KEYS}}
