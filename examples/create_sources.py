"""Create two synthetic SQLite source files."""

import argparse
import sqlite3
from contextlib import closing
from pathlib import Path


def create_sources(directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(directory / "ledger_a.sqlite")) as db, db:
        db.execute(
            """CREATE TABLE IF NOT EXISTS legacy_ledger (
                txn_ref TEXT PRIMARY KEY, acct_no TEXT, txn_amt INTEGER, ccy TEXT, dr_cr TEXT
            )"""
        )
        db.executemany(
            "INSERT INTO legacy_ledger VALUES (?, ?, ?, ?, ?) ON CONFLICT (txn_ref) DO NOTHING",
            [("T001", "A101", 1250, "INR", "CR"), ("T002", "A101", 300, "INR", "DR")],
        )
    with closing(sqlite3.connect(directory / "ledger_b.sqlite")) as db, db:
        db.execute(
            """CREATE TABLE IF NOT EXISTS "posting export" (
                reference TEXT PRIMARY KEY, account TEXT, signed_value TEXT, currency_code TEXT
            )"""
        )
        db.executemany(
            """INSERT INTO "posting export" VALUES (?, ?, ?, ?)
               ON CONFLICT (reference) DO NOTHING""",
            [("T001", "B202", "-4.25", "INR"), ("T003", "B203", "700", "JPY")],
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    create_sources(parser.parse_args().directory)
