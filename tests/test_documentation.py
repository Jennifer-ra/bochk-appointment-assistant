"""Offline checks for the public docs, configuration example and branch catalogue."""

import re
from pathlib import Path

from src.branches import FALLBACK_BRANCHES
from src.config import MAIL_KEYS
from src.districts import FALLBACK_DISTRICTS
from src.preferences import BRANCHES, DISTRICTS

ROOT = Path(__file__).resolve().parents[1]


def test_relative_markdown_links():
    for doc in (*ROOT.glob("*.md"), *(ROOT / "docs").rglob("*.md")):
        content = doc.read_text(encoding="utf-8")
        for target in re.findall(r'\]\(([^)]+)\)|href="([^"]+)"', content):
            link = target[0] or target[1]
            if link.startswith(("https://", "http://")):
                continue
            path, _, anchor = link.partition("#")
            file = (doc.parent / path).resolve() if path else doc
            assert file.is_relative_to(ROOT) and file.is_file(), (doc.name, link)
            if anchor:
                headings = re.findall(
                    r"^#+ (.+)$", file.read_text(encoding="utf-8"), re.MULTILINE
                )
                assert anchor in {
                    re.sub(r"[^\w -]", "", title.lower()).replace(" ", "-")
                    for title in headings
                }, (doc.name, link)


def test_example_and_both_readmes_cover_local_settings():
    keys = {"ASSISTANT_PORT", "DATA_DIR", *MAIL_KEYS}
    example = (ROOT / ".env.example").read_text(encoding="utf-8")
    fields = dict(re.findall(r"^(?:# )?([A-Z_]+)=(.*)$", example, re.MULTILINE))
    assert fields.keys() == keys
    assert not fields["MAIL_PASS"] and not fields["RECEIVERS"]
    for filename in ("README.md", "README.en.md"):
        text = (ROOT / filename).read_text(encoding="utf-8")
        assert all(key in text for key in keys)


def test_catalogue_keys_unique_and_districts_known():
    assert len(BRANCHES) == len(FALLBACK_BRANCHES)
    assert len(DISTRICTS) == len(FALLBACK_DISTRICTS)
    for row in BRANCHES.values():
        assert row["name"].strip() and row["district"] in DISTRICTS
