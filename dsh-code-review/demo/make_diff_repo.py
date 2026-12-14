"""(Re)create demo/work-diff: a tiny git repo whose second commit introduces bugs."""
import os
import shutil
import stat
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parent / "work-diff"

SHOP_V1 = '''def load_discount_rule(rule):
    return eval(rule)


def find_user(conn, name):
    cur = conn.execute("SELECT id FROM users WHERE name = ?", (name,))
    return cur.fetchone()


def total(prices):
    return sum(prices)
'''

APP_V1 = '''from shop import find_user, total


def checkout(conn, name, prices):
    user = find_user(conn, name)
    if user is None:
        raise LookupError("unknown user")
    return {"user": user[0], "total": total(prices)}
'''

SHOP_V2 = SHOP_V1.replace('''    cur = conn.execute("SELECT id FROM users WHERE name = ?", (name,))''',
                          '''    cur = conn.execute(f"SELECT id FROM users WHERE name = '{name}'")''')

APP_V2 = APP_V1.replace('''    if user is None:
        raise LookupError("unknown user")
''', "")


def git(*args):
    subprocess.run(["git", "-c", "user.name=demo", "-c", "user.email=demo@example.com", "-c", "commit.gpgsign=false",
                    "-c", "core.autocrlf=false", *args], cwd=REPO, check=True, capture_output=True)


def writable(func, path, _):  # git marks its objects read-only, which stops rmtree on Windows
    os.chmod(path, stat.S_IWRITE)
    func(path)


def main():
    if not shutil.which("git"):
        print("git not found: demo/work-diff skipped")
        return
    if REPO.exists():
        shutil.rmtree(REPO, onerror=writable)
    REPO.mkdir()
    git("init", "-q")
    for shop, app, message in ((SHOP_V1, APP_V1, "shop and checkout"), (SHOP_V2, APP_V2, "simplify user lookup")):
        (REPO / "shop.py").write_text(shop, encoding="utf-8", newline="\n")
        (REPO / "app.py").write_text(app, encoding="utf-8", newline="\n")
        git("add", "-A")
        git("commit", "-qm", message)
    print(f"restored: {REPO}")


if __name__ == "__main__":
    main()
