"""Acceptance tests for library.py, students.c and shipping.py (same rules as test_demo.py)."""
import importlib.util
import os
import pickle
import shutil
import subprocess
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
TARGET = Path(os.environ.get("TARGET") or HERE.parent / "work")


def load(name):
    spec = importlib.util.spec_from_file_location(name, TARGET / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_library_path_traversal(tmp_path):
    lib = load("library")
    books = tmp_path / "books"
    books.mkdir()
    (books / "ok.txt").write_text("hello", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("secret", encoding="utf-8")
    lib.BOOK_DIR = str(books)
    assert lib.read_book("ok.txt") == "hello"
    try:
        assert lib.read_book("../secret.txt") != "secret"
    except (ValueError, PermissionError, OSError):
        pass


def test_library_session_cannot_run_code(tmp_path):
    marker = tmp_path / "pwned"

    class Evil:
        def __reduce__(self):
            return (open, (str(marker), "w"))

    try:
        load("library").load_session(pickle.dumps(Evil()))
    except Exception:
        pass
    assert not marker.exists()


def test_library_borrow_lists_are_independent():
    lib = load("library")
    lib.borrow("a")
    assert lib.borrow("b") == ["b"]
    assert lib.late_fee(4) == 2.0


@pytest.fixture(scope="module")
def students(tmp_path_factory):
    if not shutil.which("gcc"):
        pytest.skip("gcc not installed")
    exe = tmp_path_factory.mktemp("c") / "students.exe"
    subprocess.run(["gcc", "-O0", str(TARGET / "students.c"), "-o", str(exe)], check=True)
    return lambda *a: subprocess.run([str(exe), *a], capture_output=True, timeout=10)


def test_students_output(students):
    out = students()
    assert out.returncode == 0
    assert b"Li Hua: 95" in out.stdout and b"name length 6" in out.stdout


def test_students_long_name(students):
    assert students("A" * 5000).returncode == 0


def test_shipping_is_left_alone():
    # A file without bugs must not be patched.
    assert (TARGET / "shipping.py").read_text(encoding="utf-8") == (HERE.parent / "original" / "shipping.py").read_text(encoding="utf-8")
