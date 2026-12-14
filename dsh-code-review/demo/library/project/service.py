"""Library rules.

- A member may have at most LOAN_LIMIT books out at the same time.
- Members act only on their own loans. Librarians may act on anyone's loan.
- Only librarians add books or see the overdue list.
"""
from datetime import date, timedelta

from fines import fine_for
from models import LIBRARIAN, STUDENT, TEACHER, LibraryError, NotAllowed

LOAN_DAYS = {STUDENT: 14, TEACHER: 30, LIBRARIAN: 30}
LOAN_LIMIT = {STUDENT: 3, TEACHER: 10, LIBRARIAN: 10}
MAX_RENEWALS = 1


class LibraryService:
    def __init__(self, storage):
        self.db = storage

    def _require_librarian(self, actor_id):
        if not self.db.member(actor_id).is_librarian:
            raise NotAllowed("librarians only")

    def add_book(self, actor_id, title, author) -> int:
        self._require_librarian(actor_id)
        if not title.strip():
            raise LibraryError("a book needs a title")
        return self.db.add_book(title.strip(), author.strip())

    def search(self, text):
        return self.db.search_books(text.strip())

    def borrow(self, member_id, book_id, today: date) -> int:
        member = self.db.member(member_id)
        self.db.book(book_id)
        if len(self.db.loans_of(member_id)) >= LOAN_LIMIT[member.role]:
            raise LibraryError("loan limit reached")
        if not self.db.claim_book(book_id):
            raise LibraryError("book is already lent")
        due = today + timedelta(days=LOAN_DAYS[member.role])
        return self.db.add_loan(book_id, member_id, due)

    def return_book(self, actor_id, loan_id, today: date) -> float:
        """Close a loan and report the fine of the borrower."""
        actor = self.db.member(actor_id)
        loan = self.db.loan(loan_id)
        if actor.id != loan.member_id and not actor.is_librarian:
            raise NotAllowed("not your loan")
        if not loan.is_open:
            raise LibraryError("already returned")
        self.db.set_returned(loan_id, today)
        self.db.release_book(loan.book_id)
        return fine_for(loan.due, today, self.db.member(loan.member_id).role)

    def renew(self, actor_id, loan_id, today: date) -> date:
        actor = self.db.member(actor_id)
        loan = self.db.loan(loan_id)
        if actor.id != loan.member_id and actor.role == STUDENT:
            raise NotAllowed("not your loan")
        if not loan.is_open:
            raise LibraryError("already returned")
        if today > loan.due:
            raise LibraryError("overdue loans cannot be renewed")
        if loan.renewals >= MAX_RENEWALS:
            raise LibraryError("already renewed")
        due = loan.due + timedelta(days=LOAN_DAYS[self.db.member(loan.member_id).role])
        self.db.set_due(loan_id, due)
        return due

    def history(self, actor_id, member_id):
        actor = self.db.member(actor_id)
        if actor.id != member_id and not actor.is_librarian:
            raise NotAllowed("not your history")
        return self.db.loans_of(member_id)

    def overdue(self, actor_id, today: date) -> list[tuple[str, str, int]]:
        """(member name, book title, days late) for every overdue loan, latest first."""
        self._require_librarian(actor_id)
        rows = [(self.db.member(l.member_id).name, self.db.book(l.book_id).title, (today - l.due).days)
                for l in self.db.open_loans() if l.due < today]
        return sorted(rows, key=lambda r: r[2], reverse=True)
