#!/usr/bin/env python3
"""Restore committed seed outputs without replacing existing local results."""
from pathlib import Path
from zipfile import ZipFile


def restore_results():
    eval_dir = Path(__file__).resolve().parents[1]
    with ZipFile(eval_dir / "results.zip") as archive:
        for member in archive.infolist():
            target = eval_dir / member.filename
            if eval_dir.resolve() not in target.resolve().parents:
                raise ValueError("Archive entry is outside eval directory")
            if not target.exists():
                archive.extract(member, eval_dir)


if __name__ == "__main__":
    restore_results()
