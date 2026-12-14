"""Acceptance tests for demo/work-diff (TARGET_DIFF overrides). Both fail right after reset."""
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

TARGET = Path(os.environ.get("TARGET_DIFF") or Path(__file__).resolve().parent.parent / "work-diff")


def check(code):
    setup = ("import sqlite3, app, shop; c = sqlite3.connect(':memory:'); "
             "c.execute('CREATE TABLE users (id INTEGER, name TEXT)'); c.execute(\"INSERT INTO users VALUES (1, 'li')\"); ")
    return subprocess.run([sys.executable, "-B", "-c", setup + code], cwd=TARGET).returncode


def test_no_sql_injection():
    assert check("assert shop.find_user(c, \"x' OR '1'='1\") is None; assert shop.find_user(c, 'li')[0] == 1") == 0


def test_unknown_user_is_rejected():
    assert check("assert app.checkout(c, 'li', [2, 3]) == {'user': 1, 'total': 5}\n"
                 "try:\n    app.checkout(c, 'nobody', [1])\nexcept LookupError:\n    pass\nelse:\n    raise SystemExit(1)") == 0
