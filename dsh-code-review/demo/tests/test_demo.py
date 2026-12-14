"""Acceptance tests. Kept outside the folder the agent sees, so they do not reveal the bugs.

They must FAIL on demo/original and PASS after a correct repair of demo/work.
TARGET selects the folder to test (default: demo/work).
"""
import importlib.util
import os
import shutil
import sqlite3
import subprocess
from pathlib import Path
from unittest import mock

import pytest

TARGET = Path(os.environ.get("TARGET") or Path(__file__).resolve().parent.parent / "work")


@pytest.fixture
def inv():
    spec = importlib.util.spec_from_file_location("inventory", TARGET / "inventory.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def db():
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE items (name TEXT, price INTEGER)")
    conn.executemany("INSERT INTO items VALUES (?, ?)", [("pen", 3), ("book", 9)])
    return conn


def test_sql_injection(inv):
    assert inv.find_item(db(), "pen") == [("pen", 3)]
    assert inv.find_item(db(), "' OR '1'='1") == []


def test_formula_cannot_run_code(inv):
    assert inv.apply_formula(10, "price - 1") == 9
    with pytest.raises(Exception):
        inv.apply_formula(10, "__import__('os').getcwd()")


def test_no_shell_injection(inv):
    with mock.patch("os.system") as system, mock.patch("subprocess.run") as run:
        try:
            inv.check_host("127.0.0.1 & echo PWNED")
        except ValueError:
            return  # rejecting the input is a valid repair
    assert not system.called
    assert run.called
    assert not run.call_args.kwargs.get("shell")
    assert "127.0.0.1 & echo PWNED" in run.call_args.args[0]


def test_average_price(inv):
    assert inv.average_price([10, 20, 30]) == 20
    try:
        inv.average_price([])
    except ValueError:
        pass


@pytest.fixture(scope="module")
def program(tmp_path_factory):
    if not shutil.which("gcc"):
        pytest.skip("gcc not installed")
    exe = tmp_path_factory.mktemp("c") / "report.exe"
    subprocess.run(["gcc", "-O0", str(TARGET / "report.c"), "-o", str(exe)], check=True)
    return lambda *a: subprocess.run([str(exe), *a], capture_output=True, text=True, timeout=10)


def test_c_greeting_and_average(program):
    out = program("Ann")
    assert out.returncode == 0 and "Hello, Ann" in out.stdout and "average: 85" in out.stdout


def test_c_format_string(program):
    assert "%x%x%x" in program("%x%x%x").stdout


def test_c_long_name(program):
    assert program("A" * 500).returncode == 0
