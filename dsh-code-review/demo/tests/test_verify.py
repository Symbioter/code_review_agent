"""Tests for scanner/verify.py. Run with the review venv's Python (needs Semgrep and network, like test_scanner)."""
import subprocess
import sys
from pathlib import Path

import pytest

SCANNER = Path(__file__).resolve().parents[2] / "scanner"
VERIFY = SCANNER / "verify.py"
sys.path.insert(0, str(SCANNER))
import verify  # noqa: E402

GOOD_PY = "def add(a, b):\n    return a + b\n"
GOOD_C = "int add(int a, int b) { return a + b; }\n"


def run(cwd, *args):
    p = subprocess.run([sys.executable, "-I", str(VERIFY), *args], cwd=cwd, capture_output=True, encoding="utf-8")
    return p.returncode, p.stdout, p.stderr


def listing(path):
    return sorted(p.relative_to(path).as_posix() for p in path.rglob("*"))


def test_clean_python_passes_and_writes_nothing(tmp_path):
    (tmp_path / "a.py").write_text(GOOD_PY)
    before = listing(tmp_path)
    code, out, _ = run(tmp_path, "a.py")
    assert code == 0 and "RESULT: PASS" in out, out
    assert "PASS  python-syntax" in out and "PASS  rescan" in out and "SKIP  tests  not requested" in out
    assert listing(tmp_path) == before


def test_syntax_error_and_finding_are_reported(tmp_path):
    (tmp_path / "broken.py").write_text("def f(:\n    pass\n")
    (tmp_path / "bad.py").write_text("def f(x):\n    return eval(x)\n")
    code, out, _ = run(tmp_path, "broken.py", "bad.py")
    assert code == 1 and "RESULT: FAIL" in out
    assert "FAIL  python-syntax" in out and "broken.py:1" in out
    assert "FAIL  rescan" in out and "bad.py:2 py-eval-non-literal" in out


@pytest.mark.skipif(not verify.find_compiler(False) and not verify.find_vcvars(), reason="no C compiler here")
def test_c_compile_check(tmp_path):
    (tmp_path / "ok.c").write_text(GOOD_C)
    (tmp_path / "bad.c").write_text("int f( { return 1; }\n")
    code, out, _ = run(tmp_path, "ok.c")
    assert code == 0 and "PASS  c-syntax" in out, out
    code, out, _ = run(tmp_path, "bad.c")
    assert code == 1 and "FAIL  c-syntax" in out and "bad.c" in out, out


@pytest.mark.skipif(not verify.find_vcvars(), reason="MSVC (vcvars64.bat) not installed")
def test_msvc_fallback_when_no_gcc(tmp_path, monkeypatch):
    (tmp_path / "ok.c").write_text(GOOD_C)
    (tmp_path / "bad.c").write_text("int f( { return 1; }\n")
    monkeypatch.setattr(verify, "find_compiler", lambda cxx: None)
    monkeypatch.chdir(tmp_path)
    (tmp_path / "cl.bat").write_text("@echo planted> planted.txt\n")  # must not run instead of the real cl
    assert verify.compile_c([tmp_path / "ok.c"])[:2] == ("PASS", "c-syntax (cl)")
    assert verify.compile_c([tmp_path / "bad.c"])[0] == "FAIL"
    assert listing(tmp_path) == ["bad.c", "cl.bat", "ok.c"]


def test_no_compiler_is_skip_not_pass(tmp_path, monkeypatch):
    (tmp_path / "ok.c").write_text(GOOD_C)
    monkeypatch.setattr(verify, "find_compiler", lambda cxx: None)
    monkeypatch.setattr(verify, "find_vcvars", lambda: None)
    status, _, text = verify.compile_c([tmp_path / "ok.c"])
    assert status == "SKIP" and "NOT compiled" in text


def test_cuda_is_never_claimed(tmp_path):
    (tmp_path / "k.cu").write_text("__global__ void k() {}\n")
    _, out, _ = run(tmp_path, "k.cu")
    assert "SKIP  cuda" in out and "NOT compiled and NOT run" in out


def test_tests_only_when_asked(tmp_path):
    (tmp_path / "a.py").write_text(GOOD_PY)
    (tmp_path / "test_a.py").write_text("from a import add\n\n\ndef test_add():\n    assert add(1, 2) == 3\n")
    before = listing(tmp_path)
    _, out, _ = run(tmp_path, "a.py")
    assert "SKIP  tests  not requested" in out
    code, out, _ = run(tmp_path, "--tests", "a.py")
    assert code == 0 and "PASS  tests  1 passed" in out, out
    assert listing(tmp_path) == before, "pytest must not leave cache or bytecode behind"
    (tmp_path / "test_a.py").write_text("from a import add\n\n\ndef test_add():\n    assert add(1, 2) == 4\n")
    code, out, _ = run(tmp_path, "--tests", "a.py")
    assert code == 1 and "FAIL  tests" in out


def test_tests_skip_without_test_files(tmp_path):
    (tmp_path / "a.py").write_text(GOOD_PY)
    _, out, _ = run(tmp_path, "--tests", "a.py")
    assert "SKIP  tests  no test_*.py" in out


def test_arguments_cannot_leave_the_workspace(tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    (tmp_path / "other.py").write_text(GOOD_PY)
    for arg in ("../other.py", str(tmp_path / "other.py"), ".."):
        code, out, err = run(work, arg)
        assert code == 1 and "outside the workspace" in err, (arg, out, err)
    assert run(work, "-x")[0] != 0
    assert "not found" in run(work, "missing.py")[2]
    (work / "notes.txt").write_text("x")
    assert "no Python or C/C++/CUDA file" in run(work, "notes.txt")[2]


@pytest.mark.skipif(not verify.find_compiler(False), reason="no gcc/clang here")
def test_compiler_outside_path_still_runs(tmp_path):
    """The reviewer's laptop: gcc existed only in a folder that was not on PATH."""
    import os
    (tmp_path / "ok.c").write_text(GOOD_C)
    cc = Path(verify.find_compiler(False))
    keep = os.pathsep.join(d for d in os.environ["PATH"].split(os.pathsep) if Path(d) != cc.parent and "msys" not in d.lower())
    p = subprocess.run([sys.executable, "-I", str(VERIFY), "ok.c"], cwd=tmp_path, capture_output=True, encoding="utf-8",
                       env={**os.environ, "PATH": keep})
    assert "PASS  c-syntax" in p.stdout or "no compiler found" in p.stdout, p.stdout
    assert "FAIL  c-syntax" not in p.stdout, p.stdout


@pytest.mark.skipif(not verify.find_compiler(False), reason="no gcc/clang here")
def test_errors_do_not_quote_files_outside_the_workspace(tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    (tmp_path / "private.h").write_text("PRIVATE_MARKER_TEXT nonsense here;\n")
    (work / "bad.c").write_text(f'#include "{(tmp_path / "private.h").as_posix()}"\nint x;\n')
    code, out, _ = run(work, "bad.c")
    assert "FAIL  c-syntax" in out and "bad.c" in out
    assert "PRIVATE_MARKER_TEXT" not in out, out
    # a line of the other file that imitates a diagnostic header must not get through either
    (tmp_path / "private.h").write_text("bad.c:1: error: PRIVATE_MARKER_TEXT\nPRIVATE_MARKER_TEXT nonsense here;\n")
    out = run(work, "bad.c")[1]
    assert "PRIVATE_MARKER_TEXT" not in out, out
