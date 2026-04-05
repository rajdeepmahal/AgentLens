"""
GT SQL Verifier

Verifies factual claims against structured (tabular) GT data using an
in-memory SQLite database.  Each GTSQLVerifier instance is private to
one evaluation call — created, used, and discarded with no shared state.

Handles four claim patterns that the fuzzy-matching path gets wrong:

  1. Count  — "16 Wellington Management contacts"
  2. List+filter — "names of contacts from Wellington Management"
  3. Keyed lookup — "Pascal Boeuf's email / institution / country"
  4. Generic column lookup — "Institution = Wellington Management"

The entity context (filter entity) is detected automatically by scanning
GT column values against the user query — no extra LLM call required.

Only activated for flat (non-pivoted) structured GT.
Pivoted/financial tables use the existing attribute-resolution path.
"""
import logging
import math
import re
import sqlite3
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# Attribute keywords that signal a count claim.
_COUNT_KEYWORDS = {"count", "number of", "how many", "quantity", "# of", "#of", "total", "amount of"}

# Financial metric keywords — when an attribute contains one of these alongside
# a count keyword (e.g., "Total Revenue"), it's a dollar amount, NOT a row count.
_FINANCIAL_METRIC_WORDS = {
    "revenue", "income", "profit", "loss", "margin", "earnings", "sales",
    "cost", "expense", "ebitda", "ebit", "assets", "liabilities", "equity",
    "debt", "cash", "capex", "opex", "dividend", "yield", "return",
    "growth", "rate", "ratio", "price", "value", "market cap", "guidance",
    "backlog", "bookings", "arpu", "gmv", "arr", "mrr", "fcf",
}

# Columns that are always high-cardinality and should not be used for entity detection
_SKIP_ENTITY_COLS = {"email", "e-mail", "url", "website", "phone", "mobile", "fax", "notes", "comments"}


class GTSQLVerifier:
    """
    In-memory SQLite verifier for flat structured GT tables.

    Usage:
        verifier = GTSQLVerifier(gt_rows, gt_columns)
        ctx = verifier.detect_entity_context(user_query)
        result = verifier.verify(claim, ctx)   # None = can't handle, fall through
        verifier.close()
    """

    def __init__(self, gt_rows: List[Dict[str, Any]], gt_columns: List[str]) -> None:
        self.gt_columns = [c for c in gt_columns if not c.startswith("_")]
        self.conn = sqlite3.connect(":memory:")
        self._build_table(gt_rows)
        self._entity_index: Dict[str, List[str]] = self._build_entity_index()

    # ── Setup ──────────────────────────────────────────────────

    def _build_table(self, rows: List[Dict[str, Any]]) -> None:
        col_defs = ", ".join(f'"{self._esc(c)}" TEXT' for c in self.gt_columns)
        self.conn.execute(f"CREATE TABLE gt ({col_defs})")
        placeholders = ", ".join("?" for _ in self.gt_columns)
        for row in rows:
            values = [self._cell_to_str(row.get(c)) for c in self.gt_columns]
            self.conn.execute(f"INSERT INTO gt VALUES ({placeholders})", values)
        self.conn.commit()

    @staticmethod
    def _cell_to_str(v: Any) -> str:
        """
        Convert a raw GT cell value to a clean string for SQLite storage.

        Rules:
          - None           → "" (missing / null)
          - float NaN/Inf  → "" (pandas null proxy — not a real value)
          - bool           → "True" / "False" (preserve boolean semantics)
          - everything else → str(v).strip() (remove leading/trailing whitespace
                              that Excel/CSV sometimes embeds in string cells)

        This normalisation ensures that:
          1. Entity-context SQL WHERE clauses match the same stripped values
             that detect_entity_context() produces.
          2. Columns that are entirely NaN (e.g. MC, FZ in Alfen) are stored as
             empty strings, so they are excluded by WHERE col != '' filters.
        """
        if v is None:
            return ""
        # Handle float NaN / Inf before calling str() so they don't
        # end up as the literal strings "nan" or "inf" in the DB.
        if isinstance(v, float):
            if math.isnan(v) or math.isinf(v):
                return ""
        # Preserve Python booleans exactly — str(True)="True", str(False)="False".
        # Do NOT strip booleans (they have no whitespace) but handle them before
        # the generic str().strip() path so False → "False" not "" (falsy guard).
        if isinstance(v, bool):
            return str(v)
        return str(v).strip()

    def _build_entity_index(self) -> Dict[str, List[str]]:
        """
        Collect distinct non-empty string values per column (low-cardinality only).
        Used for schema-driven entity context detection.
        """
        index: Dict[str, List[str]] = {}
        for col in self.gt_columns:
            if col.lower().strip() in _SKIP_ENTITY_COLS:
                continue
            cursor = self.conn.execute(
                f'SELECT DISTINCT "{self._esc(col)}" FROM gt '
                f'WHERE "{self._esc(col)}" != "" AND "{self._esc(col)}" IS NOT NULL'
            )
            values = [r[0] for r in cursor.fetchall() if r[0] and len(str(r[0]).strip()) > 1]
            # Skip high-cardinality columns (e.g., unique names, IDs)
            # Allow single-value columns (e.g., single-institution datasets)
            if 0 < len(values) < 500:
                index[col] = values
        return index

    # ── Entity context detection ───────────────────────────────

    def detect_entity_context(self, user_query: str) -> Optional[Dict[str, str]]:
        """
        Find a GT column value that appears verbatim in the user query.
        Returns the longest match to avoid false positives on short strings.

        Example:
            user_query = "contacts from Wellington Management"
            GT has Institution column with "Wellington Management"
            → {"col": "Institution", "value": "Wellington Management"}
        """
        if not user_query:
            return None

        query_lower = user_query.lower()
        best: Optional[Dict[str, str]] = None
        best_len = 2  # require at least 3 characters to avoid false positives

        for col, values in self._entity_index.items():
            for val in values:
                val_stripped = val.strip()
                if len(val_stripped) <= best_len:
                    continue
                if val_stripped.lower() in query_lower:
                    best = {"col": col, "value": val_stripped}
                    best_len = len(val_stripped)

        return best

    # ── Main entry point ───────────────────────────────────────

    def verify(
        self,
        claim: Dict[str, Any],
        entity_context: Optional[Dict[str, str]],
    ) -> Optional[Dict[str, Any]]:
        """
        Verify a single claim using SQL.
        Returns a result dict or None if this claim pattern is not handled.
        None means "fall through to existing fuzzy path."
        """
        claim_type = claim.get("claim_type", "text")
        attribute = str(claim.get("attribute", "")).strip()
        value = claim.get("value")

        if value is None:
            return None

        # Route by pattern
        # For numeric claims, prefer column lookup when the attribute is a high-quality
        # match for a GT column (exact or contained match). Word-overlap alone (e.g.,
        # "total funds" matching "Fund" column) is too loose — such attributes should
        # still route to COUNT(*). Only exact/contained column matches override the count path.
        if claim_type == "numeric":
            if self._is_count_attribute(attribute) and not self._resolve_column_exact(attribute):
                return self._verify_count(value, entity_context)
            return self._verify_numeric_column(attribute, value, entity_context)

        if claim_type == "list":
            return self._verify_list(value, attribute, entity_context)

        if claim_type in ("categorical", "text", "boolean"):
            return self._verify_categorical(attribute, value, entity_context)

        if claim_type == "date":
            return self._verify_date(attribute, value, entity_context)

        return None

    # ── Strategy: count ────────────────────────────────────────

    def _verify_count(
        self,
        claimed_value: Any,
        entity_context: Optional[Dict[str, str]],
    ) -> Optional[Dict[str, Any]]:
        try:
            claimed_int = int(float(str(claimed_value)))
        except (ValueError, TypeError):
            return None

        if entity_context:
            col = self._esc(entity_context["col"])
            val = entity_context["value"]
            sql = f'SELECT COUNT(*) FROM gt WHERE "{col}" = ?'
            cursor = self.conn.execute(sql, (val,))
            sql_display = f'SELECT COUNT(*) FROM gt WHERE "{entity_context["col"]}" = \'{val}\''
        else:
            sql_display = "SELECT COUNT(*) FROM gt"
            cursor = self.conn.execute(sql_display)

        actual = cursor.fetchone()[0]

        # Sanity check: if the claimed value is absurdly different from the row count
        # (e.g., $57 billion vs 4 rows), this is not a count claim — defer to other
        # verifiers. A genuine count mismatch shouldn't differ by more than 100x.
        if actual > 0 and claimed_int > 0:
            ratio = max(claimed_int, actual) / max(min(claimed_int, actual), 1)
            if ratio > 100:
                logger.info(
                    f"SQL count sanity check failed: claimed={claimed_int}, "
                    f"actual={actual}, ratio={ratio:.0f}x — deferring to other verifiers"
                )
                return None

        verdict = "pass" if claimed_int == actual else "fail"

        if verdict == "fail":
            diff = abs(claimed_int - actual)
            direction = "over" if claimed_int > actual else "under"
            explanation = (
                f"SQL count returned {actual}, agent claimed {claimed_int}. "
                f"Count is {direction}-stated by {diff}."
            )
        else:
            explanation = f"SQL count confirmed: {actual} rows match the filter."

        return {
            "verdict": verdict,
            "matched_gt_value": actual,
            "match_method": "sql_count",
            "sql_query": sql_display,
            "explanation": explanation,
        }

    # ── Strategy: list with optional filter ───────────────────

    def _verify_list(
        self,
        extracted_list: Any,
        attribute: str,
        entity_context: Optional[Dict[str, str]],
    ) -> Optional[Dict[str, Any]]:
        # Normalise extracted list
        if isinstance(extracted_list, list):
            items = [str(v).strip() for v in extracted_list if str(v).strip()]
        elif isinstance(extracted_list, str):
            items = [v.strip() for v in re.split(r"[,;]", extracted_list) if v.strip()]
        else:
            return None

        if not items:
            return None

        col_match = self._resolve_column(attribute)
        if not col_match:
            return None

        col_esc = self._esc(col_match)

        if entity_context:
            filter_col = self._esc(entity_context["col"])
            filter_val = entity_context["value"]
            cursor = self.conn.execute(
                f'SELECT "{col_esc}" FROM gt WHERE "{filter_col}" = ?',
                (filter_val,),
            )
            sql_display = (
                f'SELECT "{col_match}" FROM gt '
                f'WHERE "{entity_context["col"]}" = \'{filter_val}\''
            )
        else:
            cursor = self.conn.execute(f'SELECT "{col_esc}" FROM gt WHERE "{col_esc}" != ""')
            sql_display = f'SELECT "{col_match}" FROM gt'

        gt_values_raw = [str(r[0]).strip() for r in cursor.fetchall() if r[0]]

        # When the entity-filtered column is entirely empty (e.g., Annual Conference
        # has no attendees), return None so the fuzzy path can attempt verification
        # rather than producing a spurious 'fail'.
        if not gt_values_raw:
            return None

        # Many GT cells store multiple values in one cell as ";"-  or ","-separated strings
        # (e.g., "John Smith; Jane Doe" or "Vanguard, BlackRock"). Expand those cells
        # so individual items can be matched rather than requiring the whole string.
        gt_values_expanded: set = set()
        for raw_val in gt_values_raw:
            if ";" in raw_val or "," in raw_val:
                cell_items = [v.strip() for v in re.split(r"[;,]", raw_val) if v.strip()]
                gt_values_expanded.update(cell_items)
            # Always include the full cell value (handles exact single-value matches)
            gt_values_expanded.add(raw_val)

        gt_values_lower = {v.lower() for v in gt_values_expanded}
        items_lower = {v.lower() for v in items}

        missing = items_lower - gt_values_lower
        matched_count = len(items_lower) - len(missing)

        if not missing:
            verdict = "pass"
        elif matched_count / max(len(items_lower), 1) >= 0.8:
            verdict = "partial"
        else:
            verdict = "fail"

        missing_display = sorted({v for v in items if v.lower() in missing})
        explanation = (
            f"{matched_count}/{len(items_lower)} items verified against GT column "
            f'"{col_match}"'
            + (f' filtered by {entity_context["col"]}="{entity_context["value"]}"' if entity_context else "")
            + ("." if not missing_display else f". Not found: {', '.join(missing_display[:5])}.")
        )

        return {
            "verdict": verdict,
            "matched_gt_value": "; ".join(sorted(gt_values_raw)[:30]),
            "match_method": "sql_list_filter" if entity_context else "sql_list",
            "sql_query": sql_display,
            "explanation": explanation,
        }

    # ── Strategy: categorical / single-value lookup ───────────

    def _verify_categorical(
        self,
        attribute: str,
        value: Any,
        entity_context: Optional[Dict[str, str]],
    ) -> Optional[Dict[str, Any]]:
        col_match = self._resolve_column(attribute)
        if not col_match:
            return None

        col_esc = self._esc(col_match)
        value_str = str(value).strip()

        if not value_str:
            return None

        if entity_context:
            filter_col = self._esc(entity_context["col"])
            filter_val = entity_context["value"]
            cursor = self.conn.execute(
                f'SELECT "{col_esc}" FROM gt '
                f'WHERE "{filter_col}" = ? AND "{col_esc}" != ""',
                (filter_val,),
            )
            sql_display = (
                f'SELECT "{col_match}" FROM gt '
                f'WHERE "{entity_context["col"]}" = \'{filter_val}\''
            )
        else:
            cursor = self.conn.execute(
                f'SELECT "{col_esc}" FROM gt WHERE "{col_esc}" != ""'
            )
            sql_display = f'SELECT "{col_match}" FROM gt'

        gt_values = [str(r[0]).strip() for r in cursor.fetchall() if r[0]]
        if not gt_values:
            return None

        gt_lower = [v.lower() for v in gt_values]
        value_lower = value_str.lower()

        if value_lower in gt_lower:
            idx = gt_lower.index(value_lower)
            verdict = "pass"
            matched = gt_values[idx]
        else:
            verdict = "fail"
            matched = gt_values[0] if len(gt_values) == 1 else None

        explanation = (
            f'GT column "{col_match}" {"contains" if verdict == "pass" else "does not contain"} '
            f'"{value_str}"'
            + (f' (filtered by {entity_context["col"]}="{entity_context["value"]}")' if entity_context else "")
            + "."
        )

        return {
            "verdict": verdict,
            "matched_gt_value": matched,
            "match_method": "sql_exact",
            "sql_query": sql_display,
            "explanation": explanation,
        }

    # ── Strategy: date lookup with flexible parsing ───────────

    def _verify_date(
        self,
        attribute: str,
        value: Any,
        entity_context: Optional[Dict[str, str]],
    ) -> Optional[Dict[str, Any]]:
        """
        Verify a date claim by fetching the GT column value and comparing
        with flexible date parsing — handles format differences such as
        'March 15, 2026' vs '2026-03-15'.
        Returns None if the column is not found or no rows match the filter.
        """
        from datetime import datetime

        def _parse(val: Any):
            s = str(val).strip()
            for fmt in (
                "%Y-%m-%d", "%m/%d/%Y", "%d/%m/%Y", "%B %d, %Y", "%b %d, %Y",
                "%Y", "%m/%Y", "%B %Y", "%b %Y", "%d %B %Y", "%d %b %Y",
                "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S",
            ):
                try:
                    return datetime.strptime(s, fmt)
                except ValueError:
                    continue
            return None

        col_match = self._resolve_column(attribute)
        if not col_match:
            return None

        col_esc = self._esc(col_match)
        value_str = str(value).strip()
        if not value_str:
            return None

        if entity_context:
            filter_col = self._esc(entity_context["col"])
            filter_val = entity_context["value"]
            cursor = self.conn.execute(
                f'SELECT "{col_esc}" FROM gt '
                f'WHERE "{filter_col}" = ? AND "{col_esc}" != ""',
                (filter_val,),
            )
            sql_display = (
                f'SELECT "{col_match}" FROM gt '
                f'WHERE "{entity_context["col"]}" = \'{filter_val}\''
            )
        else:
            cursor = self.conn.execute(
                f'SELECT "{col_esc}" FROM gt WHERE "{col_esc}" != ""'
            )
            sql_display = f'SELECT "{col_match}" FROM gt'

        gt_values = [str(r[0]).strip() for r in cursor.fetchall() if r[0]]
        if not gt_values:
            return None

        claimed_dt = _parse(value_str)

        for gt_raw in gt_values:
            gt_dt = _parse(gt_raw)

            if claimed_dt is not None and gt_dt is not None:
                if claimed_dt.date() == gt_dt.date():
                    return {
                        "verdict": "pass",
                        "matched_gt_value": gt_raw,
                        "match_method": "sql_date_exact",
                        "sql_query": sql_display,
                        "explanation": (
                            f'GT column "{col_match}" date {gt_raw} '
                            f'matches claimed {value_str}.'
                        ),
                    }
                # Year+month match (e.g., "March 2026" vs "2026-03-15")
                if claimed_dt.year == gt_dt.year and claimed_dt.month == gt_dt.month:
                    return {
                        "verdict": "pass",
                        "matched_gt_value": gt_raw,
                        "match_method": "sql_date_month",
                        "sql_query": sql_display,
                        "explanation": (
                            f'GT column "{col_match}" date {gt_raw} '
                            f'matches claimed {value_str} at month level.'
                        ),
                    }
            else:
                # Neither parsed → string comparison fallback
                if value_str.lower() == gt_raw.lower():
                    return {
                        "verdict": "pass",
                        "matched_gt_value": gt_raw,
                        "match_method": "sql_date_string",
                        "sql_query": sql_display,
                        "explanation": (
                            f'GT column "{col_match}" value {gt_raw} '
                            f'matches claimed {value_str} (string comparison).'
                        ),
                    }

        # No match
        suffix = (
            f' (filtered by {entity_context["col"]}="{entity_context["value"]}")'
            if entity_context else ""
        )
        return {
            "verdict": "fail",
            "matched_gt_value": gt_values[0] if len(gt_values) == 1 else None,
            "match_method": "sql_date_exact",
            "sql_query": sql_display,
            "explanation": (
                f'GT column "{col_match}" contains [{", ".join(gt_values[:5])}]{suffix}, '
                f'but agent claimed {value_str}.'
            ),
        }

    # ── Strategy: non-count numeric column lookup ──────────────

    def _verify_numeric_column(
        self,
        attribute: str,
        value: Any,
        entity_context: Optional[Dict[str, str]],
    ) -> Optional[Dict[str, Any]]:
        """
        Verify a non-count numeric claim (e.g., '# of Shares = 15,000') by
        looking up the column value and comparing numerically after normalization.
        Returns None when the column has no parseable numeric values so the
        fuzzy path can take over (e.g., mixed text/number columns).
        """
        col_match = self._resolve_column(attribute)
        if not col_match:
            return None

        col_esc = self._esc(col_match)

        try:
            claimed_float = float(
                str(value).replace(",", "").replace(" ", "").replace("%", "")
            )
        except (ValueError, TypeError):
            return None

        if entity_context:
            filter_col = self._esc(entity_context["col"])
            filter_val = entity_context["value"]
            cursor = self.conn.execute(
                f'SELECT "{col_esc}" FROM gt '
                f'WHERE "{filter_col}" = ? AND "{col_esc}" != ""',
                (filter_val,),
            )
            sql_display = (
                f'SELECT "{col_match}" FROM gt '
                f'WHERE "{entity_context["col"]}" = \'{filter_val}\''
            )
        else:
            cursor = self.conn.execute(
                f'SELECT "{col_esc}" FROM gt WHERE "{col_esc}" != ""'
            )
            sql_display = f'SELECT "{col_match}" FROM gt'

        gt_values = [str(r[0]).strip() for r in cursor.fetchall() if r[0]]
        if not gt_values:
            return None

        parseable_gt: List[tuple] = []
        for gt_raw in gt_values:
            try:
                gt_float = float(
                    gt_raw.replace(",", "").replace(" ", "").replace("%", "")
                )
                parseable_gt.append((gt_raw, gt_float))
            except (ValueError, AttributeError):
                continue

        if not parseable_gt:
            # Column has no numeric values — fall through to fuzzy
            return None

        suffix = (
            f' (filtered by {entity_context["col"]}="{entity_context["value"]}")'
            if entity_context else ""
        )

        for gt_raw, gt_float in parseable_gt:
            if abs(claimed_float - gt_float) < 1e-9:
                return {
                    "verdict": "pass",
                    "matched_gt_value": gt_raw,
                    "match_method": "sql_numeric",
                    "sql_query": sql_display,
                    "explanation": (
                        f'GT column "{col_match}" contains {gt_raw}, '
                        f'matching claimed {value}{suffix}.'
                    ),
                }

        # No exact match — return fail with GT values for context
        gt_display = ", ".join(r for r, _ in parseable_gt[:5])
        return {
            "verdict": "fail",
            "matched_gt_value": parseable_gt[0][0] if len(parseable_gt) == 1 else None,
            "match_method": "sql_numeric",
            "sql_query": sql_display,
            "explanation": (
                f'GT column "{col_match}" contains [{gt_display}]{suffix}, '
                f'but agent claimed {value}.'
            ),
        }

    # ── Helpers ────────────────────────────────────────────────

    def _resolve_column(self, attribute: str) -> Optional[str]:
        """Map a claim attribute name to the closest GT column name."""
        if not attribute:
            return None
        attr_lower = attribute.strip().lower()

        # 1. Exact match (case-insensitive)
        for col in self.gt_columns:
            if col.strip().lower() == attr_lower:
                return col

        # 2. Attribute is a substring of the column name (or vice versa)
        for col in self.gt_columns:
            col_lower = col.strip().lower()
            if attr_lower in col_lower or col_lower in attr_lower:
                return col

        # 3. First significant word match
        attr_words = set(attr_lower.split()) - {"the", "a", "an", "of", "in", "for"}
        for col in self.gt_columns:
            col_words = set(col.strip().lower().split())
            if attr_words & col_words:
                return col

        return None

    def _resolve_column_exact(self, attribute: str) -> Optional[str]:
        """
        Strict variant — only case-insensitive exact match.

        Used for count-routing: an attribute like '# of Shares' has an exact
        column match and should route to column lookup rather than COUNT(*).
        An attribute like 'total funds' or 'count of funds' has no exact match
        (there's no column literally named that) and should still route to COUNT(*).
        """
        if not attribute:
            return None
        attr_lower = attribute.strip().lower()
        for col in self.gt_columns:
            if col.strip().lower() == attr_lower:
                return col
        return None

    @staticmethod
    def _is_count_attribute(attribute: str) -> bool:
        attr_lower = attribute.lower()
        has_count_keyword = any(kw in attr_lower for kw in _COUNT_KEYWORDS)
        if not has_count_keyword:
            return False
        # Exclude financial metrics: "Total Revenue" is a dollar amount, not a row count
        has_financial_word = any(fw in attr_lower for fw in _FINANCIAL_METRIC_WORDS)
        return not has_financial_word

    @staticmethod
    def _esc(col: str) -> str:
        """Escape a column name for use inside SQL double-quote identifiers."""
        return col.replace('"', '""')


    def close(self) -> None:
        self.conn.close()
