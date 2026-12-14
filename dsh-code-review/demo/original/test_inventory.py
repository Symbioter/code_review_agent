import sqlite3

from inventory import apply_formula, find_item


def test_find_item():
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE items (name TEXT, price INTEGER)")
    conn.execute("INSERT INTO items VALUES ('pen', 3)")
    assert find_item(conn, "pen") == [("pen", 3)]


def test_apply_formula():
    assert apply_formula(10, "price * 2") == 20
