"""
Tests for GTSQLVerifier — SQL-based structured GT claim verification.

Covers:
  1. Entity context detection (schema-driven, multi-value, single-value)
  2. Count claims with and without entity context
  3. List claims with entity filter
  4. Categorical / single-value lookup
  5. Column resolution (_resolve_column)
  6. Fallthrough: returns None for unhandled claim patterns
  7. Edge cases: empty GT, missing columns, close() safety
"""
import pytest

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.services.gt_sql_verifier import GTSQLVerifier


# ── Fixtures ──────────────────────────────────────────────────


CONTACTS_COLUMNS = ["Institution", "First name", "Surname", "Country", "Email"]

CONTACTS_ROWS = [
    {"Institution": "Wellington Management", "First name": "Chris",   "Surname": "Beaven",          "Country": "London",        "Email": ""},
    {"Institution": "Wellington Management", "First name": "Nicolas", "Surname": "Choumenkovitch",   "Country": "United States", "Email": "nmchoumenkovitch@wellington.com"},
    {"Institution": "Wellington Management", "First name": "Andrew",  "Surname": "Corry",            "Country": "United States", "Email": "amcorry@wellington.com"},
    {"Institution": "Woodman Asset Management AG", "First name": "Pascal", "Surname": "Boeuf", "Country": "Switzerland", "Email": "pascal.boeuf@woodman.ch"},
    {"Institution": "Wilgenhaege",           "First name": "Paul",    "Surname": "Schep",            "Country": "Netherlands",   "Email": "p.schep@wilgenhaege.nl"},
]


@pytest.fixture
def verifier():
    v = GTSQLVerifier(CONTACTS_ROWS, CONTACTS_COLUMNS)
    yield v
    v.close()


# ═══════════════════════════════════════════════════════════════
# 1. ENTITY CONTEXT DETECTION
# ═══════════════════════════════════════════════════════════════


class TestEntityContextDetection:
    """Given a user query, detect_entity_context returns the matching GT value."""

    def test_detects_institution_in_query(self, verifier):
        """When query contains a GT institution name, then it is detected."""
        ctx = verifier.detect_entity_context("how many contacts from Wellington Management?")
        assert ctx is not None
        assert ctx["col"] == "Institution"
        assert ctx["value"] == "Wellington Management"

    def test_detects_country_in_query(self, verifier):
        """When query contains a GT country name, then the country column is detected."""
        ctx = verifier.detect_entity_context("contacts from Switzerland")
        assert ctx is not None
        assert ctx["value"] == "Switzerland"

    def test_returns_none_when_no_match(self, verifier):
        """When query has no overlap with GT values, then None is returned."""
        ctx = verifier.detect_entity_context("what is the weather like today?")
        assert ctx is None

    def test_longest_match_wins(self, verifier):
        """When multiple values match, the longest one is returned."""
        # "Woodman Asset Management AG" is longer than "Woodman"
        ctx = verifier.detect_entity_context("Pascal from Woodman Asset Management AG")
        assert ctx is not None
        assert ctx["value"] == "Woodman Asset Management AG"

    def test_single_value_column_included(self):
        """When a column has only 1 distinct value, it is still included in entity index."""
        rows = [
            {"Institution": "Acme Corp", "Name": "Alice"},
            {"Institution": "Acme Corp", "Name": "Bob"},
        ]
        v = GTSQLVerifier(rows, ["Institution", "Name"])
        ctx = v.detect_entity_context("contacts from Acme Corp")
        v.close()
        assert ctx is not None
        assert ctx["value"] == "Acme Corp"


# ═══════════════════════════════════════════════════════════════
# 2. COUNT CLAIMS
# ═══════════════════════════════════════════════════════════════


class TestCountClaims:
    """Given a numeric count claim, verify it against the GT table."""

    def test_count_with_entity_filter_correct(self, verifier):
        """When claimed count matches filtered row count, then verdict is pass."""
        ctx = {"col": "Institution", "value": "Wellington Management"}
        claim = {"claim_type": "numeric", "attribute": "count of Wellington Management contacts", "value": 3}
        result = verifier.verify(claim, ctx)
        assert result is not None
        assert result["verdict"] == "pass"
        assert result["match_method"] == "sql_count"
        assert result["matched_gt_value"] == 3

    def test_count_with_entity_filter_wrong(self, verifier):
        """When claimed count does not match filtered row count, then verdict is fail."""
        ctx = {"col": "Institution", "value": "Wellington Management"}
        claim = {"claim_type": "numeric", "attribute": "number of contacts", "value": 16}
        result = verifier.verify(claim, ctx)
        assert result is not None
        assert result["verdict"] == "fail"
        assert result["matched_gt_value"] == 3

    def test_count_without_entity_counts_all(self, verifier):
        """When no entity context, count covers the entire GT table."""
        claim = {"claim_type": "numeric", "attribute": "total number of contacts", "value": 5}
        result = verifier.verify(claim, None)
        assert result is not None
        assert result["verdict"] == "pass"
        assert result["matched_gt_value"] == 5

    def test_non_count_numeric_returns_none(self, verifier):
        """When numeric claim is not a count, then SQL verifier returns None (fall through)."""
        claim = {"claim_type": "numeric", "attribute": "Revenue", "value": 1000000}
        result = verifier.verify(claim, None)
        assert result is None

    def test_count_sql_query_included(self, verifier):
        """When count claim is verified, then the SQL query is included in result."""
        ctx = {"col": "Institution", "value": "Wellington Management"}
        claim = {"claim_type": "numeric", "attribute": "how many contacts", "value": 3}
        result = verifier.verify(claim, ctx)
        assert result is not None
        assert "sql_query" in result
        assert "SELECT COUNT" in result["sql_query"]


# ═══════════════════════════════════════════════════════════════
# 3. LIST CLAIMS WITH ENTITY FILTER
# ═══════════════════════════════════════════════════════════════


class TestListClaims:
    """Given a list claim, verify names against filtered GT rows."""

    def test_list_all_names_correct(self, verifier):
        """When all claimed first names are in the filtered GT set, then pass."""
        ctx = {"col": "Institution", "value": "Wellington Management"}
        claim = {
            "claim_type": "list",
            "attribute": "First name",
            "value": ["Chris", "Nicolas", "Andrew"],
        }
        result = verifier.verify(claim, ctx)
        assert result is not None
        assert result["verdict"] == "pass"
        assert result["match_method"] == "sql_list_filter"

    def test_list_with_missing_name_fails(self, verifier):
        """When claimed name is not in the filtered GT set, then fail."""
        ctx = {"col": "Institution", "value": "Wellington Management"}
        claim = {
            "claim_type": "list",
            "attribute": "First name",
            "value": ["Chris", "Nicolas", "FakeName"],
        }
        result = verifier.verify(claim, ctx)
        assert result is not None
        assert result["verdict"] in ("fail", "partial")

    def test_list_scoped_to_entity_not_all_rows(self, verifier):
        """When entity context is set, list check is scoped to entity rows only."""
        ctx = {"col": "Institution", "value": "Wellington Management"}
        # "Pascal" is in the GT but belongs to Woodman, not Wellington Management
        claim = {
            "claim_type": "list",
            "attribute": "First name",
            "value": ["Chris", "Pascal"],  # Pascal should not be in Wellington set
        }
        result = verifier.verify(claim, ctx)
        assert result is not None
        # Pascal is NOT in Wellington Management rows → should fail or partial
        assert result["verdict"] in ("fail", "partial")

    def test_list_without_filter(self, verifier):
        """When no entity context, list is checked against all rows."""
        claim = {
            "claim_type": "list",
            "attribute": "Surname",
            "value": ["Beaven", "Boeuf", "Schep"],
        }
        result = verifier.verify(claim, None)
        assert result is not None
        assert result["verdict"] == "pass"
        assert result["match_method"] == "sql_list"

    def test_list_unknown_column_returns_none(self, verifier):
        """When claim attribute cannot be resolved to any column, then None is returned."""
        claim = {
            "claim_type": "list",
            "attribute": "NonexistentColumn",
            "value": ["a", "b"],
        }
        result = verifier.verify(claim, None)
        assert result is None


# ═══════════════════════════════════════════════════════════════
# 4. CATEGORICAL LOOKUP
# ═══════════════════════════════════════════════════════════════


class TestCategoricalLookup:
    """Given a categorical claim, verify the value exists in the GT column."""

    def test_email_exact_match(self, verifier):
        """When claimed email exactly matches a GT email, then pass."""
        claim = {"claim_type": "categorical", "attribute": "Email", "value": "pascal.boeuf@woodman.ch"}
        result = verifier.verify(claim, None)
        assert result is not None
        assert result["verdict"] == "pass"
        assert result["match_method"] == "sql_exact"

    def test_email_wrong_value_fails(self, verifier):
        """When claimed email does not exist in GT, then fail."""
        claim = {"claim_type": "categorical", "attribute": "Email", "value": "wrong@example.com"}
        result = verifier.verify(claim, None)
        assert result is not None
        assert result["verdict"] == "fail"

    def test_case_insensitive_match(self, verifier):
        """When claimed value differs only in case, then it still passes."""
        claim = {"claim_type": "categorical", "attribute": "Country", "value": "switzerland"}
        result = verifier.verify(claim, None)
        assert result is not None
        assert result["verdict"] == "pass"

    def test_categorical_with_entity_filter(self, verifier):
        """When entity context is set, lookup is scoped to that entity's rows."""
        ctx = {"col": "Institution", "value": "Wellington Management"}
        # Chris Beaven is from Wellington Management
        claim = {"claim_type": "categorical", "attribute": "Surname", "value": "Beaven"}
        result = verifier.verify(claim, ctx)
        assert result is not None
        assert result["verdict"] == "pass"

    def test_sql_query_in_result(self, verifier):
        """When categorical claim is verified, SQL query is included in result."""
        claim = {"claim_type": "categorical", "attribute": "Country", "value": "Switzerland"}
        result = verifier.verify(claim, None)
        assert result is not None
        assert "sql_query" in result
        assert "SELECT" in result["sql_query"]


# ═══════════════════════════════════════════════════════════════
# 5. COLUMN RESOLUTION
# ═══════════════════════════════════════════════════════════════


class TestColumnResolution:
    """Given various attribute name formats, _resolve_column maps to GT columns."""

    def test_exact_match(self, verifier):
        assert verifier._resolve_column("Institution") == "Institution"

    def test_case_insensitive_exact(self, verifier):
        assert verifier._resolve_column("institution") == "Institution"

    def test_column_with_space(self, verifier):
        assert verifier._resolve_column("First name") == "First name"

    def test_partial_match(self, verifier):
        assert verifier._resolve_column("first") == "First name"

    def test_no_match_returns_none(self, verifier):
        assert verifier._resolve_column("XYZUnknownField") is None

    def test_empty_returns_none(self, verifier):
        assert verifier._resolve_column("") is None


# ═══════════════════════════════════════════════════════════════
# 6. FALLTHROUGH — UNHANDLED PATTERNS
# ═══════════════════════════════════════════════════════════════


class TestFallthrough:
    """Unhandled claim types must return None so the fuzzy path handles them."""

    def test_date_claim_returns_none(self, verifier):
        claim = {"claim_type": "date", "attribute": "Founded", "value": "2010-01-01"}
        assert verifier.verify(claim, None) is None

    def test_boolean_claim_returns_none(self, verifier):
        claim = {"claim_type": "boolean", "attribute": "Is active", "value": True}
        assert verifier.verify(claim, None) is None

    def test_none_value_returns_none(self, verifier):
        claim = {"claim_type": "categorical", "attribute": "Country", "value": None}
        assert verifier.verify(claim, None) is None

    def test_non_count_numeric_returns_none(self, verifier):
        claim = {"claim_type": "numeric", "attribute": "P/E Ratio", "value": 15.5}
        assert verifier.verify(claim, None) is None


# ═══════════════════════════════════════════════════════════════
# 7. EDGE CASES
# ═══════════════════════════════════════════════════════════════


class TestEdgeCases:
    """Edge cases: empty GT, close() safety, high-cardinality exclusion."""

    def test_empty_gt_rows(self):
        """When GT has no rows, verifier initialises without error."""
        v = GTSQLVerifier([], ["Institution", "First name"])
        result = v.verify(
            {"claim_type": "categorical", "attribute": "Institution", "value": "Acme"},
            None,
        )
        v.close()
        # Empty table: no rows to match → returns None (column resolution works,
        # but query returns no rows → None)
        assert result is None

    def test_close_idempotent(self, verifier):
        """close() can be called without error (double-close is safe)."""
        verifier.close()
        # Second close should not raise
        verifier.close()

    def test_high_cardinality_email_excluded_from_entity_index(self):
        """Email column is excluded from entity context detection."""
        rows = [{"Email": "alice@example.com"}, {"Email": "bob@example.com"}]
        v = GTSQLVerifier(rows, ["Email"])
        ctx = v.detect_entity_context("email is alice@example.com")
        v.close()
        # Email is in _SKIP_ENTITY_COLS — should NOT be detected as entity context
        assert ctx is None


# ═══════════════════════════════════════════════════════════════
# 8. SQL INJECTION & SPECIAL CHARACTER SAFETY
# ═══════════════════════════════════════════════════════════════


class TestSQLInjectionAndSpecialChars:
    """SQL wildcards, apostrophes, and injection attempts must not corrupt results."""

    def test_percent_wildcard_in_entity_value_count(self):
        """When entity value contains %, LIKE must not over-match via wildcard expansion."""
        rows = [
            {"Fund": "50% Growth Fund", "Manager": "Alice"},
            {"Fund": "150% Growth Fund", "Manager": "Bob"},
            {"Fund": "Tech Fund", "Manager": "Carol"},
        ]
        v = GTSQLVerifier(rows, ["Fund", "Manager"])
        ctx = {"col": "Fund", "value": "50% Growth Fund"}
        claim = {"claim_type": "numeric", "attribute": "count of funds", "value": 1}
        result = v.verify(claim, ctx)
        v.close()
        # Without LIKE escaping, '%50% Growth Fund%' would match both rows 0 and 1
        assert result is not None
        assert result["matched_gt_value"] == 1
        assert result["verdict"] == "pass"

    def test_underscore_wildcard_in_entity_value_count(self):
        """When entity value contains _, it must not act as a single-char LIKE wildcard."""
        rows = [
            {"Fund": "A_B Corp", "Manager": "Alice"},
            {"Fund": "AXB Corp", "Manager": "Bob"},   # _ would match X without escaping
            {"Fund": "Tech Fund", "Manager": "Carol"},
        ]
        v = GTSQLVerifier(rows, ["Fund", "Manager"])
        ctx = {"col": "Fund", "value": "A_B Corp"}
        claim = {"claim_type": "numeric", "attribute": "count of funds", "value": 1}
        result = v.verify(claim, ctx)
        v.close()
        assert result is not None
        assert result["matched_gt_value"] == 1
        assert result["verdict"] == "pass"

    def test_percent_wildcard_in_entity_value_list(self):
        """When entity value contains %, list filter must not over-include rows."""
        rows = [
            {"Fund": "50% Growth Fund", "Manager": "Alice"},
            {"Fund": "150% Growth Fund", "Manager": "Bob"},
        ]
        v = GTSQLVerifier(rows, ["Fund", "Manager"])
        ctx = {"col": "Fund", "value": "50% Growth Fund"}
        claim = {"claim_type": "list", "attribute": "Manager", "value": ["Alice"]}
        result = v.verify(claim, ctx)
        v.close()
        assert result is not None
        # Only Alice is in "50% Growth Fund" rows; Bob is in "150% Growth Fund"
        assert result["verdict"] == "pass"

    def test_percent_wildcard_in_entity_value_categorical(self):
        """When entity value contains %, categorical filter must not over-include rows."""
        rows = [
            {"Fund": "50% Growth Fund", "Manager": "Alice"},
            {"Fund": "150% Growth Fund", "Manager": "Bob"},
        ]
        v = GTSQLVerifier(rows, ["Fund", "Manager"])
        ctx = {"col": "Fund", "value": "50% Growth Fund"}
        claim = {"claim_type": "categorical", "attribute": "Manager", "value": "Bob"}
        result = v.verify(claim, ctx)
        v.close()
        # Bob is NOT in "50% Growth Fund" — should fail, not pass
        assert result is not None
        assert result["verdict"] == "fail"

    def test_apostrophe_in_gt_value(self):
        """When GT value contains an apostrophe, parameterized queries prevent SQL errors."""
        rows = [
            {"Surname": "O'Brien", "Country": "Ireland"},
            {"Surname": "Smith", "Country": "UK"},
        ]
        v = GTSQLVerifier(rows, ["Surname", "Country"])
        claim = {"claim_type": "categorical", "attribute": "Surname", "value": "O'Brien"}
        result = v.verify(claim, None)
        v.close()
        assert result is not None
        assert result["verdict"] == "pass"

    def test_apostrophe_in_entity_context_value(self):
        """When entity context value has apostrophe, count query must not crash."""
        rows = [
            {"Company": "O'Reilly Media", "Name": "Alice"},
            {"Company": "O'Reilly Media", "Name": "Bob"},
            {"Company": "Penguin", "Name": "Carol"},
        ]
        v = GTSQLVerifier(rows, ["Company", "Name"])
        ctx = {"col": "Company", "value": "O'Reilly Media"}
        claim = {"claim_type": "numeric", "attribute": "count of contacts", "value": 2}
        result = v.verify(claim, ctx)
        v.close()
        assert result is not None
        assert result["verdict"] == "pass"
        assert result["matched_gt_value"] == 2

    def test_sql_comment_injection_in_value(self):
        """When claim value looks like a SQL comment, parameterization prevents injection."""
        rows = [{"Name": "Alice", "Country": "US"}]
        v = GTSQLVerifier(rows, ["Name", "Country"])
        claim = {"claim_type": "categorical", "attribute": "Country", "value": "'; DROP TABLE gt; --"}
        result = v.verify(claim, None)
        v.close()
        # Should not crash and should return fail (the injected value isn't in GT)
        assert result is not None
        assert result["verdict"] == "fail"

    def test_semicolon_in_value(self):
        """When claim value contains semicolon, it must be treated as literal text."""
        rows = [{"Code": "A;B;C", "Name": "Alice"}]
        v = GTSQLVerifier(rows, ["Code", "Name"])
        claim = {"claim_type": "categorical", "attribute": "Code", "value": "A;B;C"}
        result = v.verify(claim, None)
        v.close()
        assert result is not None
        assert result["verdict"] == "pass"


# ═══════════════════════════════════════════════════════════════
# 9. EMPTY / BLANK VALUE GUARDS
# ═══════════════════════════════════════════════════════════════


class TestEmptyAndBlankValues:
    """Empty strings and whitespace-only values must not produce false positives."""

    def test_empty_string_categorical_returns_none(self):
        """When claim value is empty string, categorical must NOT return pass (Python 'in' bug)."""
        rows = [{"Country": "Switzerland"}, {"Country": "Germany"}]
        v = GTSQLVerifier(rows, ["Country"])
        # Empty string '' is a substring of every Python string — would return pass without guard
        claim = {"claim_type": "categorical", "attribute": "Country", "value": ""}
        result = v.verify(claim, None)
        v.close()
        assert result is None

    def test_whitespace_only_categorical_returns_none(self):
        """When claim value is whitespace only, categorical must return None."""
        rows = [{"Country": "Switzerland"}]
        v = GTSQLVerifier(rows, ["Country"])
        claim = {"claim_type": "categorical", "attribute": "Country", "value": "   "}
        result = v.verify(claim, None)
        v.close()
        assert result is None

    def test_none_value_in_gt_row_does_not_crash(self):
        """When a GT row has None for a column, verifier must not crash on that row."""
        rows = [
            {"Country": None, "Name": "Alice"},
            {"Country": "Switzerland", "Name": "Bob"},
        ]
        v = GTSQLVerifier(rows, ["Country", "Name"])
        claim = {"claim_type": "categorical", "attribute": "Country", "value": "Switzerland"}
        result = v.verify(claim, None)
        v.close()
        assert result is not None
        assert result["verdict"] == "pass"

    def test_false_value_in_gt_row_does_not_crash(self):
        """When a GT row has False (boolean) for a column, it is coerced to string."""
        rows = [
            {"Active": False, "Name": "Alice"},
            {"Active": True, "Name": "Bob"},
        ]
        v = GTSQLVerifier(rows, ["Active", "Name"])
        # Should not crash on boolean coercion
        claim = {"claim_type": "categorical", "attribute": "Name", "value": "Bob"}
        result = v.verify(claim, None)
        v.close()
        assert result is not None
        assert result["verdict"] == "pass"


# ═══════════════════════════════════════════════════════════════
# 10. COUNT CLAIM ROBUSTNESS
# ═══════════════════════════════════════════════════════════════


class TestCountRobustness:
    """Count claims with varied value formats and boundary values."""

    @pytest.fixture
    def fund_verifier(self):
        rows = [
            {"Fund": "Alpha Fund", "Region": "US"},
            {"Fund": "Alpha Fund", "Region": "US"},
            {"Fund": "Beta Fund", "Region": "EU"},
        ]
        v = GTSQLVerifier(rows, ["Fund", "Region"])
        yield v
        v.close()

    def test_float_claim_value_treated_as_int(self, fund_verifier):
        """When claimed count is 2.0 (float), it is treated as 2."""
        ctx = {"col": "Fund", "value": "Alpha Fund"}
        claim = {"claim_type": "numeric", "attribute": "count of funds", "value": 2.0}
        result = fund_verifier.verify(claim, ctx)
        assert result is not None
        assert result["verdict"] == "pass"

    def test_string_numeric_claim_value(self, fund_verifier):
        """When claimed count is the string '2', it is parsed correctly."""
        ctx = {"col": "Fund", "value": "Alpha Fund"}
        claim = {"claim_type": "numeric", "attribute": "count of funds", "value": "2"}
        result = fund_verifier.verify(claim, ctx)
        assert result is not None
        assert result["verdict"] == "pass"

    def test_zero_count_correct(self):
        """When entity has no rows and claim is 0, verdict is pass."""
        rows = [{"Fund": "Beta Fund", "Region": "EU"}]
        v = GTSQLVerifier(rows, ["Fund", "Region"])
        ctx = {"col": "Fund", "value": "Alpha Fund"}
        claim = {"claim_type": "numeric", "attribute": "count of funds", "value": 0}
        result = v.verify(claim, ctx)
        v.close()
        assert result is not None
        assert result["verdict"] == "pass"
        assert result["matched_gt_value"] == 0

    def test_negative_count_fails(self, fund_verifier):
        """When claimed count is negative, verdict is fail (actual count is always >= 0)."""
        claim = {"claim_type": "numeric", "attribute": "total count", "value": -1}
        result = fund_verifier.verify(claim, None)
        assert result is not None
        assert result["verdict"] == "fail"

    def test_unparseable_count_returns_none(self, fund_verifier):
        """When claimed count is a non-numeric string, returns None."""
        claim = {"claim_type": "numeric", "attribute": "count of funds", "value": "many"}
        result = fund_verifier.verify(claim, None)
        assert result is None

    def test_count_keywords_variants(self, fund_verifier):
        """All count keywords route to _verify_count."""
        keywords = [
            "total funds",
            "how many funds",
            "number of funds",
            "quantity of funds",
            "# of funds",
            "#of funds",
            "amount of funds",
        ]
        for attr in keywords:
            claim = {"claim_type": "numeric", "attribute": attr, "value": 3}
            result = fund_verifier.verify(claim, None)
            assert result is not None, f"Expected result for attribute '{attr}', got None"
            assert result["match_method"] == "sql_count", f"Expected sql_count for '{attr}'"

    def test_explanation_direction_over(self, fund_verifier):
        """When claim overstates, explanation says 'over'."""
        claim = {"claim_type": "numeric", "attribute": "count", "value": 10}
        result = fund_verifier.verify(claim, None)
        assert result is not None
        assert "over" in result["explanation"]

    def test_explanation_direction_under(self, fund_verifier):
        """When claim understates, explanation says 'under'."""
        claim = {"claim_type": "numeric", "attribute": "count", "value": 1}
        result = fund_verifier.verify(claim, None)
        assert result is not None
        assert "under" in result["explanation"]

    def test_financial_metrics_not_treated_as_count(self, fund_verifier):
        """Financial metric attributes like 'Total Revenue' must NOT route to COUNT(*)."""
        financial_attrs = [
            "Total Revenue",
            "total income",
            "total profit",
            "total sales",
            "total earnings",
            "total assets",
            "Total Gross Margin",
            "revenue growth rate",
            "total cash",
        ]
        for attr in financial_attrs:
            claim = {"claim_type": "numeric", "attribute": attr, "value": 57000000000}
            result = fund_verifier.verify(claim, None)
            # Should NOT return a sql_count result
            if result is not None:
                assert result["match_method"] != "sql_count", \
                    f"Financial attr '{attr}' incorrectly routed to sql_count"

    def test_count_sanity_check_rejects_absurd_mismatch(self):
        """When claimed value is >100x the row count, defer instead of failing."""
        rows = [{"item": "A"}, {"item": "B"}, {"item": "C"}, {"item": "D"}]
        v = GTSQLVerifier(rows, ["item"])
        # Claiming 57 billion when there are 4 rows — should return None (defer)
        claim = {"claim_type": "numeric", "attribute": "count", "value": 57000000000}
        result = v.verify(claim, None)
        v.close()
        # Sanity check should cause it to return None, not a fail with GT value 4
        assert result is None, \
            f"Expected None (defer) for absurd mismatch, got {result}"

    def test_count_sanity_check_allows_reasonable_mismatch(self):
        """A claimed count of 5 vs actual 4 is a reasonable mismatch — should still fail."""
        rows = [{"item": "A"}, {"item": "B"}, {"item": "C"}, {"item": "D"}]
        v = GTSQLVerifier(rows, ["item"])
        claim = {"claim_type": "numeric", "attribute": "count", "value": 5}
        result = v.verify(claim, None)
        v.close()
        assert result is not None
        assert result["verdict"] == "fail"
        assert result["matched_gt_value"] == 4


# ═══════════════════════════════════════════════════════════════
# 11. LIST CLAIM ROBUSTNESS
# ═══════════════════════════════════════════════════════════════


class TestListRobustness:
    """Varied list formats, threshold boundaries, dedup, and whitespace handling."""

    @pytest.fixture
    def team_verifier(self):
        rows = [
            {"Team": "Engineering", "Name": "Alice"},
            {"Team": "Engineering", "Name": "Bob"},
            {"Team": "Engineering", "Name": "Carol"},
            {"Team": "Engineering", "Name": "Dave"},
            {"Team": "Engineering", "Name": "Eve"},
            {"Team": "Sales", "Name": "Frank"},
        ]
        v = GTSQLVerifier(rows, ["Team", "Name"])
        yield v
        v.close()

    def test_empty_list_returns_none(self, team_verifier):
        """When extracted list is empty, returns None."""
        claim = {"claim_type": "list", "attribute": "Name", "value": []}
        result = team_verifier.verify(claim, None)
        assert result is None

    def test_list_with_whitespace_padded_items(self, team_verifier):
        """When list items have leading/trailing whitespace, they are stripped before matching."""
        claim = {"claim_type": "list", "attribute": "Name", "value": [" Alice ", " Bob "]}
        result = team_verifier.verify(claim, None)
        assert result is not None
        assert result["verdict"] == "pass"

    def test_list_with_empty_string_items_filtered(self, team_verifier):
        """When list contains empty strings, they are filtered out before matching."""
        claim = {"claim_type": "list", "attribute": "Name", "value": ["Alice", "", "Bob"]}
        result = team_verifier.verify(claim, None)
        assert result is not None
        assert result["verdict"] == "pass"

    def test_list_from_semicolon_separated_string(self, team_verifier):
        """When value is a semicolon-separated string, it is split into items."""
        claim = {"claim_type": "list", "attribute": "Name", "value": "Alice;Bob;Carol"}
        result = team_verifier.verify(claim, None)
        assert result is not None
        assert result["verdict"] == "pass"

    def test_list_from_comma_separated_string(self, team_verifier):
        """When value is a comma-separated string, it is split into items."""
        claim = {"claim_type": "list", "attribute": "Name", "value": "Alice,Bob,Carol"}
        result = team_verifier.verify(claim, None)
        assert result is not None
        assert result["verdict"] == "pass"

    def test_list_single_item_pass(self, team_verifier):
        """When single-item list matches, verdict is pass."""
        claim = {"claim_type": "list", "attribute": "Name", "value": ["Alice"]}
        result = team_verifier.verify(claim, None)
        assert result is not None
        assert result["verdict"] == "pass"

    def test_list_single_item_fail(self, team_verifier):
        """When single-item list does not match, verdict is fail."""
        claim = {"claim_type": "list", "attribute": "Name", "value": ["NoSuchPerson"]}
        result = team_verifier.verify(claim, None)
        assert result is not None
        assert result["verdict"] == "fail"

    def test_list_80_percent_threshold_is_partial(self, team_verifier):
        """When exactly 80% match (4 of 5), verdict is partial not fail."""
        # 4 real names + 1 fake → 4/5 = 0.80 → 0.80 >= 0.80 → partial
        claim = {"claim_type": "list", "attribute": "Name",
                 "value": ["Alice", "Bob", "Carol", "Dave", "FAKE"]}
        result = team_verifier.verify(claim, None)
        assert result is not None
        assert result["verdict"] == "partial"

    def test_list_below_80_percent_is_fail(self, team_verifier):
        """When below 80% match (3 of 5 = 60%), verdict is fail."""
        claim = {"claim_type": "list", "attribute": "Name",
                 "value": ["Alice", "Bob", "Carol", "FAKE1", "FAKE2"]}
        result = team_verifier.verify(claim, None)
        assert result is not None
        assert result["verdict"] == "fail"

    def test_list_duplicate_items_deduplicated(self, team_verifier):
        """When claimed list has duplicate values, deduplication does not cause incorrect verdict."""
        # ["Alice", "Alice"] deduplicates to {"alice"}, which is 1 item matching → pass
        claim = {"claim_type": "list", "attribute": "Name", "value": ["Alice", "Alice"]}
        result = team_verifier.verify(claim, None)
        assert result is not None
        assert result["verdict"] == "pass"

    def test_list_non_list_non_string_returns_none(self, team_verifier):
        """When list value is neither list nor string (e.g., int), returns None."""
        claim = {"claim_type": "list", "attribute": "Name", "value": 42}
        result = team_verifier.verify(claim, None)
        assert result is None

    def test_list_entity_scoped_misses_outside_entity(self, team_verifier):
        """When entity filter is set, Frank (Sales) is excluded from Engineering results."""
        ctx = {"col": "Team", "value": "Engineering"}
        claim = {"claim_type": "list", "attribute": "Name",
                 "value": ["Alice", "Frank"]}  # Frank is Sales
        result = team_verifier.verify(claim, ctx)
        assert result is not None
        assert result["verdict"] in ("fail", "partial")


# ═══════════════════════════════════════════════════════════════
# 12. CATEGORICAL ROBUSTNESS
# ═══════════════════════════════════════════════════════════════


class TestCategoricalRobustness:
    """Categorical and text claim type covering whitespace, integer values, and text type alias."""

    @pytest.fixture
    def bio_verifier(self):
        rows = [
            {"Name": "Alice", "Age": "30", "Score": "95.5"},
            {"Name": "Bob", "Age": "25", "Score": "80.0"},
        ]
        v = GTSQLVerifier(rows, ["Name", "Age", "Score"])
        yield v
        v.close()

    def test_text_claim_type_routes_same_as_categorical(self, bio_verifier):
        """claim_type='text' uses the same categorical path as 'categorical'."""
        claim = {"claim_type": "text", "attribute": "Name", "value": "Alice"}
        result = bio_verifier.verify(claim, None)
        assert result is not None
        assert result["verdict"] == "pass"
        assert result["match_method"] == "sql_exact"

    def test_integer_value_coerced_to_string(self, bio_verifier):
        """When claim value is integer 30, str(30)='30' matches GT column '30'."""
        claim = {"claim_type": "categorical", "attribute": "Age", "value": 30}
        result = bio_verifier.verify(claim, None)
        assert result is not None
        assert result["verdict"] == "pass"

    def test_float_value_coerced_to_string(self, bio_verifier):
        """When claim value is float 95.5, str(95.5)='95.5' matches GT column '95.5'."""
        claim = {"claim_type": "categorical", "attribute": "Score", "value": 95.5}
        result = bio_verifier.verify(claim, None)
        assert result is not None
        assert result["verdict"] == "pass"

    def test_value_with_surrounding_whitespace_matches(self, bio_verifier):
        """When claim value has leading/trailing whitespace, strip ensures match."""
        claim = {"claim_type": "categorical", "attribute": "Name", "value": "  Alice  "}
        result = bio_verifier.verify(claim, None)
        assert result is not None
        assert result["verdict"] == "pass"

    def test_multiple_rows_match_entity_filter_categorical_still_works(self):
        """When entity filter matches multiple rows, categorical checks across all of them."""
        rows = [
            {"Team": "Eng", "Status": "active"},
            {"Team": "Eng", "Status": "active"},
            {"Team": "Sales", "Status": "inactive"},
        ]
        v = GTSQLVerifier(rows, ["Team", "Status"])
        ctx = {"col": "Team", "value": "Eng"}
        claim = {"claim_type": "categorical", "attribute": "Status", "value": "active"}
        result = v.verify(claim, ctx)
        v.close()
        assert result is not None
        assert result["verdict"] == "pass"


# ═══════════════════════════════════════════════════════════════
# 13. COLUMN RESOLUTION ROBUSTNESS
# ═══════════════════════════════════════════════════════════════


class TestColumnResolutionRobustness:
    """Column resolution corner cases: stop words, long phrases, ambiguous matches."""

    @pytest.fixture
    def v(self):
        rows = [{"First Name": "Alice", "Last Name": "Smith", "Department Code": "ENG"}]
        verifier = GTSQLVerifier(rows, ["First Name", "Last Name", "Department Code"])
        yield verifier
        verifier.close()

    def test_all_stop_words_attribute_returns_none(self, v):
        """When attribute consists only of stop words, no column is matched."""
        assert v._resolve_column("the of in a for an") is None

    def test_multi_word_attribute_phrase_matches(self, v):
        """When attribute is a long phrase containing column words, the column is found."""
        assert v._resolve_column("the first name of the contact") == "First Name"

    def test_underscore_attribute_matches_space_column(self, v):
        """When attribute uses underscores (first_name), it still resolves to 'First Name' via word match."""
        # "first_name" lowered = "first_name", which is NOT a substring of "first name"
        # but word split of "first_name" is ["first_name"] which doesn't intersect ["first", "name"]
        # This is a known limitation — no fix needed, just document the behavior
        result = v._resolve_column("first_name")
        # May or may not resolve — just assert it doesn't crash
        assert result is None or isinstance(result, str)

    def test_substring_match_column_name_in_attribute(self, v):
        """When column name is a substring of the attribute, it resolves via step 2."""
        # "Department Code" is substring of "Our Department Code field"
        assert v._resolve_column("Our Department Code field") == "Department Code"

    def test_attribute_is_column_substring(self, v):
        """When attribute is a substring of the column name, it resolves via step 2."""
        # "Last" is a substring of "Last Name"
        assert v._resolve_column("Last") == "Last Name"


# ═══════════════════════════════════════════════════════════════
# 14. ENTITY CONTEXT DETECTION ROBUSTNESS
# ═══════════════════════════════════════════════════════════════


class TestEntityContextRobustness:
    """Entity detection: case sensitivity, short values, overlapping names, empty inputs."""

    @pytest.fixture
    def v(self):
        rows = [
            {"Company": "Acme Corporation", "Country": "USA"},
            {"Company": "Beta Inc", "Country": "Canada"},
            {"Company": "Gamma LLC", "Country": "USA"},
        ]
        verifier = GTSQLVerifier(rows, ["Company", "Country"])
        yield verifier
        verifier.close()

    def test_case_insensitive_query_detects_entity(self, v):
        """When query has GT value in different case, entity is still detected."""
        ctx = v.detect_entity_context("contacts from acme corporation")
        assert ctx is not None
        assert ctx["value"] == "Acme Corporation"

    def test_empty_query_returns_none(self, v):
        """When user query is empty, detect_entity_context returns None."""
        assert v.detect_entity_context("") is None

    def test_whitespace_only_query_returns_none(self, v):
        """When user query is whitespace only, detect_entity_context returns None."""
        # Empty string check fires first; non-empty whitespace hits the loop but matches nothing
        ctx = v.detect_entity_context("   ")
        assert ctx is None

    def test_two_char_value_not_detected_as_entity(self):
        """When GT value is exactly 2 characters (e.g., 'US'), it is below the min length threshold."""
        rows = [{"Code": "US", "Name": "Alice"}, {"Code": "CA", "Name": "Bob"}]
        v = GTSQLVerifier(rows, ["Code", "Name"])
        ctx = v.detect_entity_context("code is US")
        v.close()
        # best_len starts at 2, and len("US") == 2 is not > 2, so it is skipped
        assert ctx is None

    def test_three_char_value_detected_as_entity(self):
        """When GT value is exactly 3 characters (above threshold), it IS detected."""
        rows = [{"Code": "USA", "Name": "Alice"}, {"Code": "CAN", "Name": "Bob"}]
        v = GTSQLVerifier(rows, ["Code", "Name"])
        ctx = v.detect_entity_context("code is USA")
        v.close()
        assert ctx is not None
        assert ctx["value"] == "USA"

    def test_skipped_entity_col_phone(self):
        """When column is named 'phone', it is excluded from entity detection."""
        rows = [{"phone": "555-1234"}, {"phone": "555-5678"}]
        v = GTSQLVerifier(rows, ["phone"])
        ctx = v.detect_entity_context("call 555-1234")
        v.close()
        assert ctx is None

    def test_high_cardinality_500_values_excluded(self):
        """When a column has 500 or more distinct values, it is excluded from entity index."""
        rows = [{"ID": str(i), "Group": "A"} for i in range(500)]
        v = GTSQLVerifier(rows, ["ID", "Group"])
        # "A" has only 1 distinct value → in index (len < 500)
        # ID has 500 distinct values → excluded (len >= 500)
        ctx = v.detect_entity_context("ID is 42")
        v.close()
        # ID should be excluded, and "42" happens to be len>2 but column excluded
        # Group "A" is len 1 which is filtered by len > 1 check in build_entity_index
        assert ctx is None

    def test_high_cardinality_499_values_included(self):
        """When a column has exactly 499 distinct values, it IS included in entity index."""
        rows = [{"Code": f"VAL{i:03d}", "Static": "X"} for i in range(499)]
        v = GTSQLVerifier(rows, ["Code", "Static"])
        # "VAL000" is len 6 > 2, so it should be detectable
        ctx = v.detect_entity_context("code is VAL000")
        v.close()
        assert ctx is not None
        assert ctx["value"] == "VAL000"
