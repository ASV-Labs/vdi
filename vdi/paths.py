"""Where things live. Works from any working directory (MCP clients spawn servers from / or ~)."""
from __future__ import annotations

import os
from pathlib import Path

PKG = Path(__file__).resolve().parent
REPO = PKG.parent
RELEASE_DATA = PKG / "release_data"
IN_CLONE = (REPO / "corpus" / "topics.json").is_file()      # running from a git clone (editable install)
EXAMPLES = REPO / "examples"
DOCS = REPO / "docs" if IN_CLONE else PKG / "_docs"         # the wheel ships docs/*.md as vdi/_docs


class CorpusNotFound(RuntimeError):
    pass


def corpus_dir() -> Path:
    """VDI_CORPUS_DIR first, then <repo>/corpus (a clone), then the copy shipped inside the package (a wheel)."""
    env = os.environ.get("VDI_CORPUS_DIR")
    cands = [Path(env).expanduser().resolve()] if env else [REPO / "corpus", PKG / "_corpus"]
    for cand in cands:
        if (cand / "topics.json").is_file():
            return cand
    raise CorpusNotFound(
        f"VDI corpus not found (looked in {', '.join(str(c) for c in cands)}). Reinstall the package, or set "
        f"VDI_CORPUS_DIR to a corpus/ folder from https://github.com/ASV-Labs/vdi.")


def lessons_inbox() -> Path:
    """Where `vdi log-lesson` writes. In a clone this is the corpus itself; an installed package is read-only for
    this purpose, so lessons go to ./vdi-lessons-inbox.md in the working directory instead."""
    if IN_CLONE or os.environ.get("VDI_CORPUS_DIR"):
        return corpus_dir() / "lessons" / "LESSONS-INBOX.md"
    return Path.cwd() / "vdi-lessons-inbox.md"
