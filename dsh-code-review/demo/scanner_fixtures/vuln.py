import os
import sqlite3
import subprocess
import yaml


def get_user(conn, name):
    # SQL injection: user input formatted into query
    cur = conn.execute(f"SELECT * FROM users WHERE name = '{name}'")
    return cur.fetchall()


def calc(expr):
    # arbitrary code execution
    return eval(expr)


def ping(host):
    # command injection via shell=True
    subprocess.run("ping -n 1 " + host, shell=True)


def load_config(text):
    # unsafe deserialization
    return yaml.load(text)


def average(nums):
    # logic bug: ZeroDivisionError on empty list
    return sum(nums) / len(nums)


if __name__ == "__main__":
    print(calc("1+2"))
    print(os.getcwd())
