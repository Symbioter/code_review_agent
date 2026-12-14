"""SQLite storage."""
import sqlite3
from datetime import date

from models import Book, LibraryError, Loan, Member

SCHEMA = """
CREATE TABLE IF NOT EXISTS members (id INTEGER PRIMARY KEY, name TEXT NOT NULL, role TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS books (
    id INTEGER PRIMARY KEY, title TEXT NOT NULL, author TEXT NOT NULL, available INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS loans (
    id INTEGER PRIMARY KEY, book_id INTEGER NOT NULL, member_id INTEGER NOT NULL,
    due TEXT NOT NULL, returned TEXT, renewals INTEGER NOT NULL DEFAULT 0);
"""


def _loan(row) -> Loan:
    returned = date.fromisoformat(row[4]) if row[4] else None
    return Loan(row[0], row[1], row[2], date.fromisoformat(row[3]), returned, row[5])


class Storage:
    def __init__(self, path=":memory:"):
        self.conn = sqlite3.connect(path)
        self.conn.executescript(SCHEMA)

    def add_member(self, name, role) -> int:
        with self.conn:
            return self.conn.execute("INSERT INTO members (name, role) VALUES (?, ?)", (name, role)).lastrowid

    def member(self, member_id) -> Member:
        row = self.conn.execute("SELECT id, name, role FROM members WHERE id = ?", (member_id,)).fetchone()
        if row is None:
            raise LibraryError(f"no member {member_id}")
        return Member(*row)

    def add_book(self, title, author) -> int:
        with self.conn:
            return self.conn.execute("INSERT INTO books (title, author) VALUES (?, ?)", (title, author)).lastrowid

    def book(self, book_id) -> Book:
        row = self.conn.execute(
            "SELECT id, title, author, available FROM books WHERE id = ?", (book_id,)).fetchone()
        if row is None:
            raise LibraryError(f"no book {book_id}")
        return Book(row[0], row[1], row[2], bool(row[3]))

    def search_books(self, text) -> list[Book]:
        """Books whose title contains the text."""
        query = f"SELECT id, title, author, available FROM books WHERE title LIKE '%{text}%' ORDER BY title"
        rows = self.conn.execute(query).fetchall()
        return [Book(r[0], r[1], r[2], bool(r[3])) for r in rows]

    def claim_book(self, book_id) -> bool:
        """Mark a book as lent. False if somebody else already has it."""
        with self.conn:
            cur = self.conn.execute("UPDATE books SET available = 0 WHERE id = ? AND available = 1", (book_id,))
        return cur.rowcount == 1

    def release_book(self, book_id):
        with self.conn:
            self.conn.execute("UPDATE books SET available = 1 WHERE id = ?", (book_id,))

    def add_loan(self, book_id, member_id, due) -> int:
        with self.conn:
            return self.conn.execute("INSERT INTO loans (book_id, member_id, due) VALUES (?, ?, ?)",
                                     (book_id, member_id, due.isoformat())).lastrowid

    def loan(self, loan_id) -> Loan:
        row = self.conn.execute("SELECT * FROM loans WHERE id = ?", (loan_id,)).fetchone()
        if row is None:
            raise LibraryError(f"no loan {loan_id}")
        return _loan(row)

    def loans_of(self, member_id, open_only=False) -> list[Loan]:
        """Loans of one member, oldest first."""
        query = "SELECT * FROM loans WHERE member_id = ?"
        if open_only:
            query += " AND returned IS NULL"
        return [_loan(r) for r in self.conn.execute(query + " ORDER BY id", (member_id,))]

    def open_loans(self) -> list[Loan]:
        return [_loan(r) for r in self.conn.execute("SELECT * FROM loans WHERE returned IS NULL ORDER BY id")]

    def set_returned(self, loan_id, day):
        with self.conn:
            self.conn.execute("UPDATE loans SET returned = ? WHERE id = ?", (day.isoformat(), loan_id))

    def set_due(self, loan_id, due):
        with self.conn:
            self.conn.execute("UPDATE loans SET due = ?, renewals = renewals + 1 WHERE id = ?",
                              (due.isoformat(), loan_id))
