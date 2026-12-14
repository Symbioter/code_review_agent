"""Restore demo/work from demo/original. Extra files in demo/work are kept."""
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
shutil.copytree(HERE / "original", HERE / "work", dirs_exist_ok=True)
print(f"restored: {HERE / 'work'}")

import make_diff_repo  # noqa: E402  (same folder as this script)

make_diff_repo.main()
