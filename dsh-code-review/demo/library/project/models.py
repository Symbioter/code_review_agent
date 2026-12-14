"""Data objects of the campus library."""
from dataclasses import dataclass
from datetime import date

STUDENT = "student"
TEACHER = "teacher"
LIBRARIAN = "librarian"


@dataclass(frozen=True)
class Member:
    id: int
    name: str
    role: str

    @property
    def is_librarian(self) -> bool:
        return self.role == LIBRARIAN


@dataclass(frozen=True)
class Book:
    id: int
    title: str
    author: str
    available: bool


@dataclass(frozen=True)
class Loan:
    id: int
    book_id: int
    member_id: int
    due: date
    returned: date | None = None
    renewals: int = 0

    @property
    def is_open(self) -> bool:
        return self.returned is None


class LibraryError(Exception):
    """A request the library refuses."""


class NotAllowed(LibraryError):
    """The acting member may not do this."""
