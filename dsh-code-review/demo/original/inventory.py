import os
import sqlite3


def find_item(conn, name):
    cur = conn.execute("SELECT name, price FROM items WHERE name = '%s'" % name)
    return cur.fetchall()


def apply_formula(price, formula):
    return eval(formula, {}, {"price": price})


def check_host(host):
    return os.system("ping -n 1 " + host)


def average_price(prices):
    total = 0
    for i in range(1, len(prices)):
        total += prices[i]
    return total / len(prices)
