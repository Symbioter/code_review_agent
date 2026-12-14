"""Run Semgrep (registry + our rules) on files or folders and print compact JSON findings.

Usage: python scan.py PATH [PATH ...]
       python scan.py --diff BASE     (inside a git repo: only what changed since BASE)
"""
import ast
import difflib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

RULES = Path(__file__).resolve().parent / "rules"
SEMGREP = Path(sys.executable).with_name("semgrep.exe" if os.name == "nt" else "semgrep")
MAIN_EXTS = {".py", ".c", ".h", ".cpp", ".cc", ".hpp"}
CUDA_EXTS = {".cu", ".cuh"}
SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", ".dsh-home"}
BATCH = 100  # shortcut: keeps the Windows command line short; use --targets if repos get huge


def inside(path, base):
    return path.resolve().is_relative_to(base.resolve())


def safe_env():
    """The folder being reviewed is untrusted: nothing in it, and nothing its git config names, may run."""
    path = [d for d in os.environ.get("PATH", "").split(os.pathsep)
            if Path(d).is_absolute() and not inside(Path(d), Path.cwd())]
    return {**os.environ, "PATH": os.pathsep.join(path), "PYTHONUTF8": "1",
            "NoDefaultCurrentDirectoryInExePath": "1",
            "GIT_NO_LAZY_FETCH": "1", "GIT_ALLOW_PROTOCOL": "none",  # a partial clone must not fetch
            "GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "core.fsmonitor", "GIT_CONFIG_VALUE_0": "false"}


def semgrep(files, configs, extra=()):
    cmd = [str(SEMGREP), "scan", "--json", "--quiet", "--metrics=off", "--disable-nosem", *extra]
    for c in configs:
        cmd += ["--config", str(c)]
    # cwd is our own folder, so programs looked up by name are never taken from the reviewed folder.
    p = subprocess.run(cmd + [str(f) for f in files], capture_output=True, encoding="utf-8",
                       cwd=RULES.parent, env=safe_env())
    # A failed scan must never look like "no findings".
    if p.returncode not in (0, 1) or not p.stdout.strip():
        sys.exit(f"semgrep failed (exit {p.returncode}):\n{p.stderr or p.stdout}")
    return json.loads(p.stdout)


def collect(path):
    if path.is_file():
        return [path]
    found = []
    for root, dirs, names in os.walk(path):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        found += [Path(root) / n for n in sorted(names)]
    return [f for f in found if inside(f, path)]  # no symlink or junction leading out


def scan(paths):
    files = []
    for path in map(Path, paths):
        if not path.exists():
            sys.exit(f"not found: {path}")
        files += [f.resolve() for f in collect(path) if f.suffix.lower() in MAIN_EXTS | CUDA_EXTS]
    main = [f for f in files if f.suffix.lower() in MAIN_EXTS]
    cuda = [f for f in files if f.suffix.lower() in CUDA_EXTS]
    runs = []
    # Files are passed one by one, so git tracking and ignore rules cannot silently drop them.
    for i in range(0, len(main), BATCH):
        runs.append(semgrep(main[i:i + BATCH], ["p/python", "p/c", RULES / "python.yaml", RULES / "c-cuda.yaml"]))
    # Semgrep does not know .cu, so force it, with C/C++ rules only.
    for i in range(0, len(cuda), BATCH):
        runs.append(semgrep(cuda[i:i + BATCH], [RULES / "c-cuda.yaml"], ["--scan-unknown-extensions"]))

    def short(p):
        return Path(os.path.relpath(p)).as_posix()

    findings = [{"source": "Semgrep", "file": short(r["path"]), "line": r["start"]["line"],
                 "rule": r["check_id"].split(".")[-1], "severity": r["extra"]["severity"],
                 "message": r["extra"]["message"], "end": r["end"]["line"]}
                for run in runs for r in run["results"]]
    errors = [e.get("message", str(e)) for run in runs for e in run["errors"]]
    findings.sort(key=lambda f: (f["file"], f["line"]))
    return {"scanned": [short(f) for f in files], "findings": findings, "errors": errors}


# --- diff mode --------------------------------------------------------------
# Only git plumbing (rev-parse, ls-tree, cat-file): porcelain like `git diff` or `git status` can run
# programs named in the repo's config (external diff, textconv, filters, fsmonitor), and this scanner
# runs outside DSH's sandbox.
C_DEF = re.compile(r"^(?!\s)(?:[\w:<>*&]+[\s*&]+)+(\w+)\s*\([^;{}]*\)\s*\{", re.M)
CALL = re.compile(r"\b([A-Za-z_]\w*)\s*(?:<<<[^;]*?>>>)?\s*\(")


def git(*args):
    env = safe_env()
    # An absolute path: Windows would otherwise try a git.exe lying in the reviewed folder first.
    names = ("git.exe",) if os.name == "nt" else ("git",)
    exe = next((str(Path(d, n)) for d in env["PATH"].split(os.pathsep) for n in names if Path(d, n).is_file()), None)
    if not exe:
        sys.exit("git not found on PATH")
    p = subprocess.run([exe, *args], capture_output=True, env=env)
    if p.returncode:
        sys.exit(f"git {args[0]} failed: {p.stderr.decode(errors='replace').strip()}")
    return p.stdout


def text_of(data):
    return data.decode("utf-8", errors="replace").splitlines()


def changes(base):
    """Compare the working tree (under the current folder) with commit BASE."""
    if base.startswith("-"):
        sys.exit(f"bad base ref: {base}")
    commit = git("rev-parse", "--verify", "--quiet", "--end-of-options", f"{base}^{{commit}}").decode().strip()
    old = {}
    for entry in git("ls-tree", "-r", "-z", commit).split(b"\0"):
        if entry:
            meta, path = entry.split(b"\t", 1)
            old[path.decode("utf-8", errors="replace")] = meta.split()[2].decode()
    new = {f.relative_to(".").as_posix(): f for f in collect(Path(".")) if f.suffix.lower() in MAIN_EXTS | CUDA_EXTS}
    changed = {}
    for path, f in new.items():
        before = text_of(git("cat-file", "blob", old[path])) if path in old else []
        after = text_of(f.read_bytes())
        if before == after:
            continue
        lines = set()
        for tag, _, _, j1, j2 in difflib.SequenceMatcher(None, before, after, autojunk=False).get_opcodes():
            if tag in ("replace", "insert"):
                lines.update(range(j1 + 1, j2 + 1))
            elif tag == "delete":  # a removed check: the lines around the hole count as changed
                lines.update({max(j1, 1), j1 + 1})
        hunks = list(difflib.unified_diff(before, after, f"a/{path}", f"b/{path}", lineterm="", n=3))
        changed[path] = {"lines": lines, "diff": "\n".join(hunks), "text": after}
    deleted = [p for p in old if p not in new and Path(p).suffix.lower() in MAIN_EXTS | CUDA_EXTS]
    return commit, new, changed, deleted


def functions(path, lines):
    """(name, first line, last line, names it calls) for each function in one file."""
    source = "\n".join(lines)
    if path.endswith(".py"):
        try:
            tree = ast.parse(source)
        except (SyntaxError, ValueError):
            return []
        return [(n.name, n.lineno, n.end_lineno,
                 {getattr(c.func, "id", getattr(c.func, "attr", None)) for c in ast.walk(n) if isinstance(c, ast.Call)})
                for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    found = []
    # shortcut: regex and brace counting, misses macros and braces inside strings; use tree-sitter if that hurts
    for m in C_DEF.finditer(source):
        depth, end = 0, m.end() - 1
        while end < len(source):
            depth += {"{": 1, "}": -1}.get(source[end], 0)
            if depth == 0:
                break
            end += 1
        found.append((m.group(1), source.count("\n", 0, m.start()) + 1, source.count("\n", 0, end) + 1,
                      set(CALL.findall(source[m.end():end]))))
    return found


def context(new, changed):
    """For each changed function: who calls it and what it calls, inside this folder."""
    texts = {p: text_of(f.read_bytes()) for p, f in new.items()}
    defs = {p: functions(p, t) for p, t in texts.items()}
    where = {}
    for path, found in defs.items():
        for name, start, _, _ in found:
            where.setdefault(name, []).append(f"{path}:{start}")
    result = []
    for path, change in changed.items():
        for name, start, end, calls in defs[path]:
            if not change["lines"] & set(range(start, end + 1)):
                continue
            use = re.compile(rf"\b{re.escape(name)}\s*(?:<<<.*?>>>)?\s*\(")
            own = {f"{path}:{start}"}
            callers = [f"{p}:{i}: {line.strip()[:160]}" for p, t in texts.items() for i, line in enumerate(t, 1)
                       if use.search(line) and f"{p}:{i}" not in own]
            callees = [f"{c} at {w}" for c in sorted(filter(None, calls)) if c != name for w in where.get(c, [])]
            result.append({"file": path, "function": name, "lines": [start, end],
                           "callers": callers[:8], "more_callers": max(0, len(callers) - 8), "callees": callees[:8]})
    return result


def scan_diff(base):
    commit, new, changed, deleted = changes(base)
    report = scan([p for p in changed]) if changed else {"scanned": [], "findings": [], "errors": []}
    for f in report["findings"]:
        span = set(range(f["line"], f.pop("end", f["line"]) + 1))
        f["status"] = "本次改动" if span & changed.get(f["file"], {}).get("lines", set()) else "已有问题"
    return {"mode": "diff", "base": base, "base_commit": commit[:12], **report, "deleted_files": deleted,
            "changes": [{"file": p, "changed_lines": sorted(c["lines"]), "diff": c["diff"]} for p, c in changed.items()],
            "functions": context(new, changed)}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    args = sys.argv[1:]
    if not args:
        sys.exit(__doc__)
    if args[0] == "--diff":
        report = scan_diff(args[1] if len(args) > 1 else "HEAD~1")
    else:
        report = scan(args)
        for f in report["findings"]:
            f.pop("end", None)
        if not report["scanned"]:
            report["errors"].append("no Python or C/C++/CUDA file found, nothing was scanned")
    print(json.dumps(report, indent=2, ensure_ascii=False))
