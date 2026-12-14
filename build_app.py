"""Build a one-file desktop executable with PyInstaller.

Usage:
  python build_app.py
"""

from __future__ import annotations

import os
from pathlib import Path

import PyInstaller.__main__

ROOT = Path(__file__).resolve().parent
ENTRY = ROOT / "garsyn" / "desktop.py"
SEP = os.pathsep


def main() -> int:
    PyInstaller.__main__.run(
        [
            str(ENTRY),
            "--name=garsyn",
            "--onefile",
            "--noconfirm",
            "--clean",
            f"--paths={ROOT}",
            f"--add-data={ROOT / 'garsyn' / 'templates'}{SEP}garsyn/templates",
            f"--add-data={ROOT / 'garsyn' / 'static'}{SEP}garsyn/static",
            "--hidden-import=garsyn",
            "--hidden-import=garsyn.web",
            "--hidden-import=garsyn.minimax",
            "--hidden-import=garsyn.config",
            "--hidden-import=webview",
            "--collect-all=webview",
            "--collect-all=flask",
        ]
    )
    print(f"built executable under {ROOT / 'dist' / 'garsyn'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
