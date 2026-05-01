"""
IR Chat CSV Parser

Parses and validates IR Chat test plan CSVs. The schema is separate from
the Q-agent CSV format and uses IR Chat-specific columns.

Required columns (case-insensitive):
  ID, Category, Question, Expected_Behavior, Pass_Criteria, Hard_Gate,
  Expected_Source_Type

Pass_Criteria may be pipe-delimited to express multiple criteria.
"""
import csv
import io
from dataclasses import dataclass, field
from typing import List, Tuple

REQUIRED_COLUMNS = {
    "id",
    "category",
    "question",
    "expected_behavior",
    "pass_criteria",
    "hard_gate",
    "expected_source_type",
}

VALID_CATEGORIES = {"A1", "A2", "A3", "B1", "B2", "B3"}

_TRUTHY = {"true", "yes", "y", "1"}
_FALSY = {"false", "no", "n", "0"}


@dataclass
class IRChatRow:
    id: str
    category: str
    question: str
    expected_behavior: str
    pass_criteria: List[str]
    hard_gate: bool
    expected_source_type: str
    row_index: int


@dataclass
class IRChatParseResult:
    valid: bool
    rows: List[IRChatRow] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


class IRChatCSVParser:
    """Validates and parses IR Chat CSV test plans."""

    def parse(self, content: str) -> IRChatParseResult:
        errors: List[str] = []
        warnings: List[str] = []

        if not content or not content.strip():
            return IRChatParseResult(valid=False, errors=["CSV file is empty"])

        # Strip a leading UTF-8 BOM if the caller decoded with plain utf-8.
        # The API endpoint reads files with utf-8-sig (which strips it), but
        # callers passing pre-decoded strings (tests, in-memory paths) may
        # leave the BOM in place — it would otherwise corrupt the first
        # column name (e.g. "ID" → "﻿ID") and fail required-column
        # validation.
        content = content.lstrip("﻿")

        try:
            reader = csv.DictReader(io.StringIO(content))
            fieldnames = reader.fieldnames
            rows_raw = list(reader)
        except Exception as e:
            return IRChatParseResult(valid=False, errors=[f"Failed to parse CSV: {e}"])

        if not fieldnames:
            return IRChatParseResult(valid=False, errors=["CSV file has no header row"])

        if not rows_raw:
            return IRChatParseResult(valid=False, errors=["CSV file has no data rows (only a header)"])

        # Build case-insensitive column map: lower_name -> original_name
        col_map = {col.strip().lower(): col for col in fieldnames}

        missing = REQUIRED_COLUMNS - set(col_map.keys())
        if missing:
            found = ", ".join(fieldnames)
            return IRChatParseResult(
                valid=False,
                errors=[
                    f"CSV is missing required columns: {', '.join(sorted(missing))}. "
                    f"Found columns: {found}"
                ],
            )

        rows: List[IRChatRow] = []

        for idx, raw in enumerate(rows_raw):
            row_num = idx + 2  # 1-based + header row

            def col(name: str) -> str:
                return (raw.get(col_map[name]) or "").strip()

            row_id = col("id")
            category = col("category").upper()
            question = col("question")
            expected_behavior = col("expected_behavior")
            pass_criteria_raw = col("pass_criteria")
            hard_gate_raw = col("hard_gate").lower()
            expected_source_type = col("expected_source_type")

            if not row_id:
                errors.append(f"Row {row_num}: ID column is empty")
                continue
            if not question:
                errors.append(f"Row {row_num}: Question column is empty")
                continue
            if not pass_criteria_raw:
                errors.append(f"Row {row_num}: Pass_Criteria column is empty")
                continue

            if category not in VALID_CATEGORIES:
                errors.append(
                    f"Row {row_num}: Invalid Category '{category}'. "
                    f"Must be one of: {', '.join(sorted(VALID_CATEGORIES))}"
                )
                continue

            if hard_gate_raw not in _TRUTHY | _FALSY:
                errors.append(
                    f"Row {row_num}: Hard_Gate must be true/false, got '{hard_gate_raw}'"
                )
                continue

            hard_gate = hard_gate_raw in _TRUTHY

            pass_criteria = [c.strip() for c in pass_criteria_raw.split("|") if c.strip()]

            rows.append(IRChatRow(
                id=row_id,
                category=category,
                question=question,
                expected_behavior=expected_behavior,
                pass_criteria=pass_criteria,
                hard_gate=hard_gate,
                expected_source_type=expected_source_type,
                row_index=idx,
            ))

        if errors:
            return IRChatParseResult(valid=False, errors=errors, warnings=warnings)

        return IRChatParseResult(valid=True, rows=rows, warnings=warnings)


ir_chat_csv_parser = IRChatCSVParser()
