"""Normalize, load, and reconcile a batch of transactions."""

import sqlite3
from collections import defaultdict
from contextlib import closing
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path

from .profile import SourceProfile


class MigrationError(Exception):
    """The batch could not be migrated or reconciled."""


@dataclass(frozen=True)
class MigrationReport:
    source_system: str
    rows_reconciled: int
    rows_inserted: int
    totals_minor_by_currency: dict[str, int]


CREATE_TRANSACTIONS = """
CREATE TABLE IF NOT EXISTS transactions (
    source_system TEXT NOT NULL,
    transaction_id TEXT NOT NULL,
    account_id TEXT NOT NULL,
    currency TEXT NOT NULL,
    amount_minor INTEGER NOT NULL,
    PRIMARY KEY (source_system, transaction_id)
) STRICT
"""


def _identifier(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _id(value: object, label: str) -> str:
    if type(value) not in (str, int) or not str(value).strip():
        raise MigrationError(f"{label} must be a nonempty text or integer value.")
    return str(value)


def _amount_minor(value: object, decimals: int, sign: int) -> int:
    if type(value) not in (str, int):
        raise MigrationError("Amount must be stored as text or integer for exact conversion.")
    try:
        amount = Decimal(value)
    except InvalidOperation as exc:
        raise MigrationError("Amount is not a valid decimal.") from exc
    if not amount.is_finite():
        raise MigrationError("Amount must be finite.")
    # The integer ratio preserves every input digit, independent of Decimal context.
    if amount and not -decimals <= amount.adjusted() <= 18 - decimals:
        raise MigrationError("Amount is outside the supported minor-unit range.")
    numerator, denominator = amount.as_integer_ratio()
    units, remainder = divmod(numerator * 10**decimals, denominator)
    if remainder:
        raise MigrationError("Amount contains fractions of a minor unit.")
    units *= sign
    if not -(2**63) <= units < 2**63:
        raise MigrationError("Amount exceeds SQLite's integer range.")
    return units


def _read_transactions(
    source: sqlite3.Connection, profile: SourceProfile
) -> dict[str, tuple[str, str, int]]:
    table = _identifier(profile.table)
    # Discover actual columns first. SQLite can interpret unknown quoted names as literals.
    schema = source.execute(
        "SELECT name FROM pragma_table_info(?)", (profile.table,)
    )
    actual_columns = {name for (name,) in schema}
    columns = [profile.transaction_id, profile.account_id, profile.currency, profile.amount]
    if profile.direction is not None:
        columns.append(profile.direction)
    missing = set(columns) - actual_columns
    if missing:
        raise MigrationError(f"Missing columns in {profile.table}: {', '.join(sorted(missing))}")

    projection = ", ".join(map(_identifier, columns))
    transactions = {}
    for raw_id, raw_account, currency, amount, *direction in source.execute(
        f"SELECT {projection} FROM {table}"
    ):
        transaction_id = _id(raw_id, "Transaction ID")
        if transaction_id in transactions:
            raise MigrationError(f"Duplicate source transaction {transaction_id!r}.")
        try:
            if not isinstance(currency, str) or currency not in profile.currency_decimals:
                raise MigrationError(f"Unsupported currency {currency!r}.")
            decimals = profile.currency_decimals[currency] if profile.amount_unit == "major" else 0
            if direction:
                code = str(direction[0])
                if direction[0] is None or code not in profile.direction_signs:
                    raise MigrationError("Unrecognized direction code.")
                magnitude = _amount_minor(amount, decimals, profile.direction_signs[code])
                if magnitude * profile.direction_signs[code] < 0:
                    raise MigrationError("Expected an unsigned amount with a direction code.")
                units = magnitude
            else:
                units = _amount_minor(amount, decimals, 1)
            account = _id(raw_account, "Account ID")
        except MigrationError as exc:
            raise MigrationError(f"Transaction {transaction_id!r}: {exc}") from exc
        transactions[transaction_id] = (account, currency, units)
    if not transactions:
        raise MigrationError("The source has no transactions.")
    return transactions


def migrate(
    source_path: str | Path, target_path: str | Path, profile: SourceProfile
) -> MigrationReport:
    """Commit a batch only when the target agrees with all normalized source rows."""
    source_path = Path(source_path).resolve()
    target_path = Path(target_path).resolve()
    if source_path == target_path or (
        source_path.exists() and target_path.exists() and source_path.samefile(target_path)
    ):
        raise MigrationError("Source and target must be separate databases.")

    try:
        with closing(sqlite3.connect(source_path.as_uri() + "?mode=ro", uri=True)) as source:
            expected = _read_transactions(source, profile)
        with closing(sqlite3.connect(target_path)) as target, target:
            target.execute("BEGIN IMMEDIATE")
            target.execute(CREATE_TRANSACTIONS)
            inserted = target.executemany(
                """
                INSERT INTO transactions
                    (source_system, transaction_id, account_id, currency, amount_minor)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT (source_system, transaction_id) DO NOTHING
                """,
                (
                    (profile.source_system, transaction_id, *transaction)
                    for transaction_id, transaction in expected.items()
                ),
            ).rowcount
            totals: dict[str, int] = defaultdict(int)
            for transaction_id, transaction in expected.items():
                actual = target.execute(
                    """SELECT account_id, currency, amount_minor FROM transactions
                       WHERE source_system = ? AND transaction_id = ?""",
                    (profile.source_system, transaction_id),
                ).fetchone()
                if actual != transaction:
                    raise MigrationError(f"Reconciliation failed for transaction {transaction_id!r}.")
                _, currency, amount = actual
                totals[currency] += amount
    except sqlite3.Error as exc:
        raise MigrationError(f"Database operation failed: {exc}") from exc

    return MigrationReport(profile.source_system, len(expected), inserted, dict(totals))
