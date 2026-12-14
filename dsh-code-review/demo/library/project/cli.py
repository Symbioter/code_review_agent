"""Command line front end.  Example: python cli.py --as 1 borrow 2"""
import argparse
import sys
from datetime import date

from models import LibraryError
from service import LibraryService
from storage import Storage


def build_parser():
    parser = argparse.ArgumentParser(description="Campus library")
    parser.add_argument("--db", default="library.db")
    parser.add_argument("--as", dest="actor", type=int, required=True, help="id of the acting member")
    sub = parser.add_subparsers(dest="command", required=True)

    add = sub.add_parser("add-book")
    add.add_argument("title")
    add.add_argument("author")

    search = sub.add_parser("search")
    search.add_argument("text")

    borrow = sub.add_parser("borrow")
    borrow.add_argument("book", type=int)

    for name in ("return", "renew"):
        cmd = sub.add_parser(name)
        cmd.add_argument("loan", type=int)

    history = sub.add_parser("history")
    history.add_argument("member", type=int)

    sub.add_parser("overdue")
    return parser


def run(args, library, today, out=print):
    if args.command == "add-book":
        out(f"added book {library.add_book(args.actor, args.title, args.author)}")
    elif args.command == "search":
        for book in library.search(args.text):
            state = "free" if book.available else "lent"
            out(f"{book.id:4}  {book.title} / {book.author}  [{state}]")
    elif args.command == "borrow":
        out(f"loan {library.borrow(args.actor, args.book, today)}")
    elif args.command == "return":
        fine = library.return_book(args.actor, args.loan, today)
        out(f"returned, fine {fine:.2f} yuan")
    elif args.command == "renew":
        out(f"new due date {library.renew(args.actor, args.loan, today)}")
    elif args.command == "history":
        for loan in library.history(args.actor, args.member):
            out(f"{loan.id:4}  book {loan.book_id}  due {loan.due}  returned {loan.returned or '-'}")
    elif args.command == "overdue":
        for name, title, days in library.overdue(args.actor, today):
            out(f"{name:12} {title}  {days} days")


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        run(args, LibraryService(Storage(args.db)), date.today())
    except LibraryError as err:
        print(f"error: {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
