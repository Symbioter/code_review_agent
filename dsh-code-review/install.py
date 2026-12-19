"""Install the code review plugin and skill into DSH. It never touches API keys or credentials.

Usage: python install.py [--profile desktop|web] [--dsh-home DIR] [--auto-verify on|off]

--auto-verify on  lets the compile check and rescan (code_verify without tests) run without asking.
                  Default: off. Editing files and running tests always ask.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent
ENTRY = "review-approval-gate"


def add_plugin(patch, plugin):
    """Point the profile's patch file at the installed plugin, keeping everything else."""
    name_line = "      name: '" + plugin.as_posix().replace("'", "''") + "'"
    lines = patch.read_text(encoding="utf-8").splitlines()
    backup = patch.with_name(patch.name + ".bak-review")
    if not backup.exists():
        shutil.copy2(patch, backup)
    for i, line in enumerate(lines):
        if line.strip() == f"- id: {ENTRY}":
            if i + 1 >= len(lines) or not lines[i + 1].strip().startswith("name:"):
                sys.exit(f"unexpected entry in {patch}; edit it by hand")
            lines[i + 1] = name_line
            break
    else:
        lines = [x for x in lines if x.strip() != "[]"]
        lines += ["- insert:", f"    - id: {ENTRY}", name_line]
    patch.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--profile", default="desktop", help="desktop (DSH app) or web (dsh web)")
    ap.add_argument("--dsh-home", default=os.environ.get("DSH_HOME") or str(Path.home() / ".dsh"))
    ap.add_argument("--auto-verify", choices=("on", "off"), help="skip the prompt for the compile check and rescan (default off)")
    args = ap.parse_args()
    if sys.version_info < (3, 10):
        sys.exit("Python 3.10 or newer is needed")
    home = Path(args.dsh_home).expanduser().resolve()
    patch = home / "profiles" / args.profile / "cordis.patch.yml"
    if not patch.is_file():
        sys.exit(f"{patch} not found.\nStart DSH ({args.profile}) once, close it, then run this again.")

    dest = home / "code-review"
    print(f"[1/5] copy files to {dest}")
    for part in ("plugin", "scanner"):
        shutil.copytree(PACKAGE / part, dest / part, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns("__pycache__"))

    venv = dest / "venv"
    python = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    print(f"[2/5] create venv and install semgrep, pytest (a few minutes)")
    if not python.exists():
        subprocess.run([sys.executable, "-m", "venv", str(venv)], check=True)
    if not python.exists():  # e.g. MSYS2 Python on Windows builds venv/bin instead of venv/Scripts
        sys.exit(f"{python} was not created by {sys.executable}.\nInstall Python from python.org, delete {venv}, and run that one.")
    subprocess.run([str(python), "-m", "pip", "install", "--quiet", "--disable-pip-version-check",
                    "-r", str(dest / "scanner" / "requirements.txt")], check=True)

    print("[3/5] install skill")
    skill = home / "skills" / "review-repair" / "SKILL.md"
    skill.parent.mkdir(parents=True, exist_ok=True)
    skill.write_text((PACKAGE / "skill" / "SKILL.md").read_text(encoding="utf-8"), encoding="utf-8")

    config = dest / "config.json"
    if args.auto_verify:
        config.write_text(json.dumps({"autoVerify": args.auto_verify == "on"}) + "\n", encoding="utf-8")
    state = json.loads(config.read_text(encoding="utf-8")).get("autoVerify") if config.is_file() else False
    print(f"      auto-approve of verification: {'ON' if state is True else 'off'} (change with --auto-verify on|off)")
    print(f"[4/5] register plugin in {patch}")
    add_plugin(patch, dest / "plugin" / "index.mjs")

    print("[5/5] check")
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "bad.py").write_text("def f(x):\n    return eval(x)\n", encoding="utf-8")
        p = subprocess.run([str(python), "-I", str(dest / "scanner" / "scan.py"), "bad.py"], cwd=tmp,
                           capture_output=True, encoding="utf-8")
        ok = p.returncode == 0 and any(f["rule"] == "py-eval-non-literal" for f in json.loads(p.stdout)["findings"])
        v = subprocess.run([str(python), "-I", str(dest / "scanner" / "verify.py"), "bad.py"], cwd=tmp,
                           capture_output=True, encoding="utf-8")
    if not ok:
        sys.exit(f"FAILED: scan does not work (internet needed for Semgrep rules).\n{p.stderr[-2000:]}")
    print("  OK  Semgrep scan finds a planted eval()")
    if v.returncode != 1 or "RESULT: FAIL" not in v.stdout or "py-eval-non-literal" not in v.stdout:
        sys.exit(f"FAILED: verify.py does not work.\n{v.stdout}{v.stderr[-2000:]}")
    print("  OK  verify.py runs (compile check + rescan)")
    subprocess.run([str(python), "-m", "pytest", "--version"], check=True, capture_output=True)
    print("  OK  pytest installed")
    node = shutil.which("node")
    if node:
        subprocess.run([node, str(dest / "plugin" / "test.mjs")], check=True)
    else:
        print("  --  plugin self-check skipped (Node not installed)")
    if not shutil.which("gcc"):
        print("  --  gcc not found: C compile checks will not work")
    print("\nDONE. Close DSH completely and open it again.")
    print("Then add your model yourself: Settings > Models > Add model provider > Custom model API.")


if __name__ == "__main__":
    main()
