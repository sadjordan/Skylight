"""Shared CLI input, confirmation, and external editor helpers."""

from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path


def prompt_yes_no(prompt: str) -> bool:
    """Prompt the user and return ``True`` only for explicit yes responses."""
    answer = input(prompt).strip().lower()
    return answer in ("yes", "y")


def edit_text_in_editor(initial_text: str) -> str | None:
    """Open ``initial_text`` in ``$EDITOR`` (falling back to nano/vi) and return edits."""
    editor = os.environ.get("EDITOR") or os.environ.get("VISUAL") or "nano"
    temp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            suffix=".txt",
            encoding="utf-8",
            delete=False,
        ) as tmp:
            tmp.write(initial_text)
            temp_path = Path(tmp.name)

        try:
            subprocess.run([editor, str(temp_path)], check=True)
        except FileNotFoundError:
            subprocess.run(["vi", str(temp_path)], check=True)

        return temp_path.read_text(encoding="utf-8").rstrip("\n")
    except Exception as exc:
        print(f"Unable to open editor: {exc}")
        return None
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)

