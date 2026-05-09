#!/usr/bin/env python3
"""Remove outputs and execution counts from Jupyter notebooks before commit."""

import json
import subprocess
import sys
from pathlib import Path


def strip_notebook_outputs(notebook_path: Path) -> bool:
    """Return True when the notebook file was modified."""
    try:
        with notebook_path.open("r", encoding="utf-8") as f:
            notebook = json.load(f)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"[strip-notebook-outputs] Skipping {notebook_path}: {exc}")
        return False

    changed = False
    for cell in notebook.get("cells", []):
        if cell.get("cell_type") != "code":
            continue

        if cell.get("outputs"):
            cell["outputs"] = []
            changed = True

        if cell.get("execution_count") is not None:
            cell["execution_count"] = None
            changed = True

    if not changed:
        return False

    with notebook_path.open("w", encoding="utf-8") as f:
        json.dump(notebook, f, indent=1, ensure_ascii=False)
        f.write("\n")

    print(f"[strip-notebook-outputs] Cleaned {notebook_path}")
    return True


def list_tracked_notebooks() -> list[Path]:
    """Return tracked .ipynb files from git index."""
    try:
        result = subprocess.run(
            ["git", "ls-files", "*.ipynb"],
            check=True,
            capture_output=True,
            text=True,
        )
    except (OSError, subprocess.CalledProcessError) as exc:
        print(f"[strip-notebook-outputs] Could not list tracked notebooks: {exc}")
        return []

    return [Path(line.strip()) for line in result.stdout.splitlines() if line.strip()]


def main(argv: list[str]) -> int:
    notebook_files = [Path(arg) for arg in argv[1:] if arg.endswith(".ipynb")]
    if not notebook_files:
        notebook_files = list_tracked_notebooks()

    if not notebook_files:
        return 0

    changed_files = [path for path in notebook_files if strip_notebook_outputs(path)]

    if changed_files:
        # Non-zero exit tells pre-commit to stop commit so user can review and re-stage changes.
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
