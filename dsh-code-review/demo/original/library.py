import os
import pickle

BOOK_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "books")


def read_book(title):
    with open(os.path.join(BOOK_DIR, title), encoding="utf-8") as f:
        return f.read()


def load_session(blob):
    return pickle.loads(blob)


def borrow(book, borrowed=[]):
    borrowed.append(book)
    return borrowed


def late_fee(days_late, daily_rate=0.5):
    return days_late * daily_rate
