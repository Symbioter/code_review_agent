"""Check patched files in ONE command: compile check, optional pytest, Semgrep rescan.

Usage: python verify.py [--tests] FILE_OR_FOLDER [...]      (run inside the workspace)
Prints one PASS / FAIL / SKIP line per step. Exit code 1 if any step failed. Writes no files.
--tests also runs pytest, which EXECUTES the workspace's test code.
"""
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # python -I leaves the script folder out
import scan  # noqa: E402

C_EXTS = {".c"}
CXX_EXTS = {".cpp", ".cc"}
MAX_FILES = 200
# Windows installs that are usually not on PATH (the reviewer's laptop had gcc only in MSYS2).
EXTRA_DIRS = [r"C:\msys64\ucrt64\bin", r"C:\msys64\mingw64\bin", r"C:\Program Files\LLVM\bin"] if os.name == "nt" else []
CMD_UNSAFE = set('"&|<>^%!')


def rel(path):
    return Path(os.path.relpath(path)).as_posix()


def tail(text, n=12):
    lines = [x for x in text.strip().splitlines() if x.strip()]
    return "\n".join("      " + x[:200] for x in lines[-n:])


# Only real diagnostic headers: gcc/clang "path:line[:col]: error|warning|note: ...", "In file included from path:line",
# MSVC "path(line): error ...". A source line quoted from some other file cannot pass for one of these by luck.
DIAG = re.compile(r"^(?:In file included from |\s+from )?(?P<p>(?:[A-Za-z]:)?[^:(]+?)(?::\d+(?::\d+)?:\s(?:fatal error|error|warning|note):|:\d+[,:]|\(\d+(?:,\d+)?\)\s?:\s(?:fatal )?(?:error|warning))")


def own_diagnostics(text, base):
    """Compiler messages only about files inside the workspace: an #include of a file elsewhere makes the
    compiler quote that file's lines in its errors, and those must not reach the model."""
    kept = []
    for line in text.splitlines():
        m = DIAG.match(line)
        if m and scan.inside(Path(base, m.group('p').strip()), Path.cwd()):
            kept.append(line)
    return tail("\n".join(kept))


def find_compiler(cxx):
    names = ("g++", "clang++") if cxx else ("gcc", "clang")
    exe = ".exe" if os.name == "nt" else ""
    dirs = scan.safe_env()["PATH"].split(os.pathsep) + EXTRA_DIRS
    return next((str(Path(d, n + exe)) for n in names for d in dirs if Path(d, n + exe).is_file()), None)


def find_vcvars():
    """MSVC through Visual Studio's own vswhere; None elsewhere."""
    if os.name != "nt":
        return None
    vswhere = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"), "Microsoft Visual Studio/Installer/vswhere.exe")
    if not vswhere.is_file():
        return None
    out = subprocess.run([str(vswhere), "-latest", "-products", "*", "-requires",
                          "Microsoft.VisualStudio.Component.VC.Tools.x86.x64", "-property", "installationPath"],
                         capture_output=True, encoding="utf-8", errors="replace", env=scan.safe_env()).stdout.strip()
    bat = Path(out, "VC/Auxiliary/Build/vcvars64.bat") if out else None
    return bat if bat and bat.is_file() else None


def compile_c(files):
    """(status, label, text) for C/C++ syntax checks; nothing is built or run."""
    if not files:
        return None
    cc = {cxx: find_compiler(cxx) for cxx in (False, True)}
    vcvars = None
    bad, good, label = [], [], set()
    for f in files:
        cxx = f.suffix.lower() in CXX_EXTS
        env, home = scan.safe_env(), None  # home: a trusted cwd, never the workspace (cmd.exe looks in cwd first)
        if cc[cxx]:
            home = Path(cc[cxx]).parent
            name = Path(cc[cxx]).stem
            # Never quote source lines in messages (an #include of another folder would leak them).
            caret = "-fno-caret-diagnostics" if "clang" in name else "-fno-diagnostics-show-caret"
            cmd = [cc[cxx], "-Wall", "-fsyntax-only", caret, str(f)]
            # MSYS2's gcc cannot start unless its own folder is on PATH (the reviewer's case: it was not).
            env["PATH"] = str(Path(cc[cxx]).parent) + os.pathsep + env["PATH"]
        else:
            vcvars = vcvars or find_vcvars()
            if not (vcvars and not CMD_UNSAFE & set(str(f))):
                return ("SKIP", "c-syntax", "no compiler found (gcc, clang or MSVC): C/C++ was NOT compiled")
            # One string, so cmd.exe sees our own quotes.
            home = vcvars.parent
            cmd = f'"{os.environ.get("SystemRoot", r"C:\\Windows")}\\System32\\cmd.exe" /s /c "call "{vcvars}" >nul && cl /nologo /Zs "{f}""'
            name = "cl"
        try:
            p = subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="replace", env=env,
                               cwd=home, timeout=120)
        except subprocess.TimeoutExpired:
            bad.append(f"{rel(f)} (compiler timed out after 120 s)")
            continue
        label.add(name)
        if p.returncode:
            bad.append(f"{rel(f)} (exit code {p.returncode})\n{own_diagnostics(p.stdout + p.stderr, f.parent)}")
        else:
            good.append(rel(f))
    tag = f"c-syntax ({', '.join(sorted(label))})"
    return ("FAIL", tag, "\n".join(bad)) if bad else ("PASS", tag, " ".join(good))


def python_syntax(files):
    bad = []
    for f in files:
        try:
            compile(f.read_bytes(), str(f), "exec")
        except (SyntaxError, ValueError) as e:
            bad.append(f"{rel(f)}:{getattr(e, 'lineno', '?')}: {getattr(e, 'msg', e)}")
    return ("FAIL", "python-syntax", "\n".join(bad)) if bad else ("PASS", "python-syntax", " ".join(rel(f) for f in files))


def run_tests(enabled):
    if not enabled:
        return ("SKIP", "tests", "not requested")
    if not any(f.suffix == ".py" and f.name.startswith("test_") for f in scan.collect(Path("."))):
        return ("SKIP", "tests", "no test_*.py in the workspace")
    try:
        p = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--tb=short"],
                           capture_output=True, encoding="utf-8", errors="replace", timeout=180,
                           env={**scan.safe_env(), "PYTHONDONTWRITEBYTECODE": "1"})
    except subprocess.TimeoutExpired:
        return ("FAIL", "tests", "timed out after 180 s")
    last = p.stdout.strip().splitlines()[-1:] or [""]
    if p.returncode == 5:
        return ("SKIP", "tests", "pytest collected no tests")
    return ("PASS", "tests", last[0]) if p.returncode == 0 else ("FAIL", "tests", tail(p.stdout + p.stderr, 15))


def rescan(files):
    try:
        report = scan.scan([str(f) for f in files])
    except SystemExit as e:
        return ("FAIL", "rescan", f"scanner error: {e}")
    note = f" (Semgrep could not parse {len(report['errors'])} item(s), e.g. CUDA kernels)" if report["errors"] else ""
    if not report["findings"]:
        return ("PASS", "rescan", f"0 findings{note}")
    shown = "\n".join(f"      {f['file']}:{f['line']} {f['rule']}" for f in report["findings"][:10])
    return ("FAIL", "rescan", f"{len(report['findings'])} finding(s) left{note}\n{shown}")


def main(args):
    tests = "--tests" in args
    paths = [a for a in args if a != "--tests"]
    if not paths or any(a.startswith("-") for a in paths):
        sys.exit(__doc__)
    cwd, files = Path.cwd(), []
    for p in map(Path, paths):
        if not p.exists():
            sys.exit(f"not found: {p}")
        if not scan.inside(p, cwd):
            sys.exit(f"outside the workspace: {p}")
        files += [f.resolve() for f in scan.collect(p)]
    files = sorted({f for f in files if f.suffix.lower() in scan.MAIN_EXTS | scan.CUDA_EXTS})
    if not files:
        sys.exit("no Python or C/C++/CUDA file in the arguments")
    if len(files) > MAX_FILES:
        sys.exit(f"{len(files)} files: give at most {MAX_FILES}")
    cuda = [f for f in files if f.suffix.lower() in scan.CUDA_EXTS]
    steps = [
        python_syntax([f for f in files if f.suffix == ".py"]) if any(f.suffix == ".py" for f in files) else None,
        compile_c([f for f in files if f.suffix.lower() in C_EXTS | CXX_EXTS]),
        ("SKIP", "cuda", f"{len(cuda)} CUDA file(s) NOT compiled and NOT run") if cuda else None,
        run_tests(tests),
        rescan(files),
    ]
    steps = [s for s in steps if s]
    print(f"verify: {len(files)} file(s)")
    for status, name, text in steps:
        print(f"{status:<5} {name}  {text}")
    failed = any(s[0] == "FAIL" for s in steps)
    print(f"RESULT: {'FAIL' if failed else 'PASS'}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
