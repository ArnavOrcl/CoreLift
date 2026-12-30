import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from corelift import MigrationError, load_profile, migrate


EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class MigrationTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source = self.root / "source.sqlite"
        self.target = self.root / "target.sqlite"
        self.profile = load_profile(EXAMPLES / "ledger_a.json")
        with closing(sqlite3.connect(self.source)) as db, db:
            db.execute("CREATE TABLE legacy_ledger (txn_ref, acct_no, txn_amt, ccy, dr_cr)")
            db.executemany(
                "INSERT INTO legacy_ledger VALUES (?, ?, ?, ?, ?)",
                [("T001", "A101", 1250, "INR", "CR"), ("T002", "A101", 300, "INR", "DR")],
            )

    def test_different_layouts_and_repeat(self):
        first = migrate(self.source, self.target, self.profile)
        self.assertEqual(first.rows_inserted, 2)
        self.assertEqual(first.totals_minor_by_currency, {"INR": 950})
        second_profile = load_profile(EXAMPLES / "ledger_b.json")
        with closing(sqlite3.connect(self.source)) as db, db:
            db.execute('CREATE TABLE "posting export" (reference, account, signed_value, currency_code)')
            db.executemany(
                'INSERT INTO "posting export" VALUES (?, ?, ?, ?)',
                [("T001", "B202", "-4.25", "INR"), ("T003", "B203", "700", "JPY")],
            )
        second = migrate(self.source, self.target, second_profile)
        self.assertEqual(second.totals_minor_by_currency, {"INR": -425, "JPY": 700})
        repeat = migrate(self.source, self.target, self.profile)
        self.assertEqual((repeat.rows_inserted, repeat.rows_reconciled), (0, 2))
        with closing(sqlite3.connect(self.target)) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM transactions").fetchone(), (4,))

    def test_failed_reconciliation_rolls_back_batch(self):
        migrate(self.source, self.target, self.profile)
        with closing(sqlite3.connect(self.target)) as db, db:
            db.execute("""
                CREATE TRIGGER corrupt_debit AFTER INSERT ON transactions
                WHEN NEW.transaction_id = 'T004'
                BEGIN
                    UPDATE transactions SET amount_minor = -NEW.amount_minor
                    WHERE source_system = NEW.source_system AND transaction_id = NEW.transaction_id;
                END
            """)
        with closing(sqlite3.connect(self.source)) as db, db:
            db.executemany(
                "INSERT INTO legacy_ledger VALUES (?, ?, ?, ?, ?)",
                [("T003", "A101", 200, "INR", "CR"), ("T004", "A101", 100, "INR", "DR")],
            )
        with self.assertRaisesRegex(MigrationError, "Reconciliation failed.*T004"):
            migrate(self.source, self.target, self.profile)
        with closing(sqlite3.connect(self.target)) as db:
            self.assertEqual(
                db.execute("SELECT transaction_id FROM transactions ORDER BY transaction_id").fetchall(),
                [("T001",), ("T002",)],
            )

    def test_invalid_profile_column_fails_before_opening_target(self):
        self.profile.amount = "wrong_name"
        with self.assertRaisesRegex(MigrationError, "Missing columns.*wrong_name"):
            migrate(self.source, self.target, self.profile)
        self.assertFalse(self.target.exists())

    def test_fractional_minor_unit_fails_before_opening_target(self):
        with closing(sqlite3.connect(self.source)) as db, db:
            db.execute("UPDATE legacy_ledger SET txn_amt = '1250.001' WHERE txn_ref = 'T001'")
        with self.assertRaisesRegex(MigrationError, "fractions of a minor unit"):
            migrate(self.source, self.target, self.profile)
        self.assertFalse(self.target.exists())
