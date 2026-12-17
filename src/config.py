"""Read only the desktop project's local environment and optional legacy mail file."""

import json
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env", interpolate=False)


def get_data_dir():
    """Use an explicit data path when configured, otherwise keep data in the project."""
    explicit = os.getenv("DATA_DIR", "").strip()
    return Path(explicit).expanduser().resolve() if explicit else ROOT / "data"


def load_config():
    """Use a single mail source. Never mix an old SMTP host with a new password."""
    path = get_data_dir() / "config.json"
    try:
        saved = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(saved, dict):
            return {"email": {}}
        mail = saved.get("email")
    except FileNotFoundError:
        mail = None
    except (OSError, ValueError):
        return {"email": {}}
    if mail is None:
        mail = {
            k: os.getenv(k.upper(), "")
            for k in (
                "mail_host",
                "mail_port",
                "mail_user",
                "mail_pass",
                "sender",
                "receivers",
            )
        }
    return {"email": mail if isinstance(mail, dict) else {}}
