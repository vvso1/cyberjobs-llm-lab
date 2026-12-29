"""Write a SHA-256 manifest for the public, reviewable artifacts."""
from __future__ import annotations

import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXCLUDE_PARTS = {".git", "__pycache__", "models", "vendor", "work", "private", "raw"}
EXCLUDE_NAMES = {"MANIFEST.sha256", ".DS_Store", "Thumbs.db"}
BINARY_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".pdf", ".docx", ".pptx", ".xlsx", ".zip"}


def main() -> None:
    rows = []
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file():
            continue
        if path.name in EXCLUDE_NAMES:
            continue
        if any(part in EXCLUDE_PARTS for part in path.relative_to(ROOT).parts):
            continue
        data = path.read_bytes()
        if path.suffix.lower() not in BINARY_SUFFIXES:
            # .gitattributes stores text as LF; hash the content a fresh clone
            # will have so MANIFEST.sha256 verifies on any platform.
            data = data.replace(b"\r\n", b"\n")
        digest = hashlib.sha256(data).hexdigest()
        rows.append(f"{digest}  {path.relative_to(ROOT).as_posix()}")
    (ROOT / "MANIFEST.sha256").write_text("\n".join(rows) + "\n", encoding="utf-8", newline="\n")
    print(f"wrote {len(rows)} entries")


if __name__ == "__main__":
    main()
