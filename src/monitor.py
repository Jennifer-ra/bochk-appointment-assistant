"""BOCHK field normalization adapted from wsbjj/bochk_monitor_web (MIT)."""

from datetime import datetime

BOCHK_BASE = "https://transaction.bochk.com/whk/form/openAccount/"


def normalize_date(value):
    """Convert date fields to a canonical YYYYMMDD key."""
    text = str(value).strip().replace("-", "/")
    for fmt in ("%Y%m%d", "%d/%m/%Y", "%Y/%m/%d"):
        if fmt == "%Y%m%d" and len(text) != 8:
            continue
        try:
            return datetime.strptime(text, fmt).strftime("%Y%m%d")
        except ValueError:
            continue
    raise ValueError("无法识别日历日期。")


def parse_branch_list(rows):
    """Use the same name as the simplified Chinese form."""
    for row in rows:
        name = row.get("messageCn") or row.get("message") or row.get("branchName")
        yield {"code": row["value"], "name": name if isinstance(name, str) else ""}
