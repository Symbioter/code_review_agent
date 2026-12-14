"""(Re)create the library workspace.

Usage: python reset.py [folder]          one commit, for reviewing the whole project
       python reset.py --diff [folder]   two commits, for /review-repair --diff HEAD~1
The default folder is ~/campus-library. Nothing from this folder or secret/ is copied into it.
"""
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
MARK = "campus.setup"  # git setting that tells this script a folder is one it made
sys.dont_write_bytecode = True


def git(target, *args):
    return subprocess.run(["git", "-c", "user.name=Lin", "-c", "user.email=lin@campus.example",
                           "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false", *args],
                          cwd=target, check=True, capture_output=True, text=True).stdout.strip()


def writable(func, path, _):  # git marks its objects read-only, which stops rmtree on Windows
    os.chmod(path, stat.S_IWRITE)
    func(path)


def remove_old(target):
    if not target.exists() or not any(target.iterdir()):
        return
    mine = (target / ".git").is_dir() and subprocess.run(
        ["git", "config", "--local", "--get", MARK], cwd=target, capture_output=True).returncode == 0
    if not mine:
        sys.exit(f"{target} is not a folder made by this script; not touching it.")
    shutil.rmtree(target, onerror=writable)


def first_version(final):
    """The project as it was before the second commit (needs secret/base.py, which is not part of the published repo)."""
    base = HERE / "secret" / "base.py"
    if not base.exists():
        sys.exit("--diff needs secret/base.py, which is not published (it would reveal the answers).")
    scope = {}
    exec(compile(base.read_text(encoding="utf-8"), str(base), "exec"), scope)
    first = dict(final)
    for name, new, old in scope["UNDO"]:
        assert first[name].count(new) == 1, (name, new)
        first[name] = first[name].replace(new, old)
    return first


def build(target, diff=False):
    final = {f.name: f.read_text(encoding="utf-8") for f in (HERE / "project").iterdir() if f.is_file()}
    commits = [(first_version(final), "library system"), (final, "update")] if diff else [(final, "library system")]
    remove_old(target)
    target.mkdir(parents=True, exist_ok=True)
    git(target, "init", "-q", "-b", "main")
    git(target, "config", MARK, "true")
    (target / ".gitignore").write_text("__pycache__/\n*.db\n*.exe\n", encoding="utf-8", newline="\n")
    for files, message in commits:
        for name, text in files.items():
            (target / name).write_text(text, encoding="utf-8", newline="\n")
        git(target, "add", "-A")
        git(target, "commit", "-qm", message)


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--diff"]
    folder = Path(args[0] if args else Path.home() / "campus-library").resolve()
    build(folder, "--diff" in sys.argv[1:])
    print(f"ready: {folder}")
