"""Configuration for a source transaction layout."""

import json
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class SourceProfile:
    source_system: str
    table: str
    transaction_id: str
    account_id: str
    amount: str
    currency: str
    amount_unit: str
    currency_decimals: dict[str, int]
    direction: str | None = None
    direction_signs: dict[str, int] = field(default_factory=dict)

    def __post_init__(self) -> None:
        names = [
            self.source_system, self.table, self.transaction_id,
            self.account_id, self.amount, self.currency,
        ]
        if self.direction is not None:
            names.append(self.direction)
        if any(not isinstance(name, str) or not name.strip() or "\x00" in name for name in names):
            raise ValueError("Source system, table, and column names must be nonempty strings.")
        if self.amount_unit not in ("minor", "major"):
            raise ValueError("amount_unit must be minor or major.")
        if not isinstance(self.currency_decimals, dict) or not self.currency_decimals:
            raise ValueError("Configure an exponent for each supported currency.")
        for code, places in self.currency_decimals.items():
            if (not isinstance(code, str) or len(code) != 3 or not code.isascii()
                    or not code.isalpha() or not code.isupper()
                    or type(places) is not int or not 0 <= places <= 9):
                raise ValueError("Use uppercase currency codes and integer exponents from 0 to 9.")
        if not isinstance(self.direction_signs, dict):
            raise ValueError("direction_signs must be a mapping.")
        if (self.direction is not None) != bool(self.direction_signs):
            raise ValueError("Configure direction and direction_signs together.")
        for code, sign in self.direction_signs.items():
            if not isinstance(code, str) or not code.strip() or type(sign) is not int or sign not in (-1, 1):
                raise ValueError("Direction codes must map to integer signs of -1 or 1.")


def load_profile(path: str | Path) -> SourceProfile:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("The source profile must be a JSON object.")
    return SourceProfile(**data)
