"""
Tests for Financial Synonyms module.

Given the built-in financial synonym registry,
When queried or merged with user dictionaries,
Then correct synonym mappings are returned.
"""
import pytest
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.core.financial_synonyms import (
    FINANCIAL_SYNONYMS,
    get_true_synonyms,
    get_contextual_approximations,
    get_all_synonyms,
    build_synonym_map,
    find_canonical,
    merge_with_user_dictionary,
)


# ═══════════════════════════════════════════════════════════════
# 1. REGISTRY SIZE AND STRUCTURE
# ═══════════════════════════════════════════════════════════════

class TestRegistryStructure:

    def test_has_26_plus_metrics(self):
        """Given FINANCIAL_SYNONYMS, When counted, Then at least 26 entries."""
        assert len(FINANCIAL_SYNONYMS) >= 26

    def test_each_entry_has_required_keys(self):
        """Given each entry, When checked, Then has true_synonyms and contextual_approximations."""
        for canonical, entry in FINANCIAL_SYNONYMS.items():
            assert "true_synonyms" in entry, f"Missing true_synonyms for {canonical}"
            assert "contextual_approximations" in entry, f"Missing contextual_approximations for {canonical}"
            assert isinstance(entry["true_synonyms"], list)
            assert isinstance(entry["contextual_approximations"], list)

    def test_true_synonyms_not_empty(self):
        """Given each entry, When checked, Then true_synonyms is non-empty."""
        for canonical, entry in FINANCIAL_SYNONYMS.items():
            assert len(entry["true_synonyms"]) > 0, f"Empty true_synonyms for {canonical}"


# ═══════════════════════════════════════════════════════════════
# 2. find_canonical()
# ═══════════════════════════════════════════════════════════════

class TestFindCanonical:

    def test_roe_finds_canonical(self):
        """Given 'ROE', When find_canonical, Then 'LTM Return on Equity (ROE)'."""
        result = find_canonical("ROE")
        assert result == "LTM Return on Equity (ROE)"

    def test_pe_finds_canonical(self):
        """Given 'P/E', When find_canonical, Then 'Price-to-Earnings (P/E)'."""
        result = find_canonical("P/E")
        assert result == "Price-to-Earnings (P/E)"

    def test_gross_margin_finds_canonical(self):
        """Given 'Gross margin', When find_canonical, Then 'Gross profit margin'."""
        result = find_canonical("Gross margin")
        assert result == "Gross profit margin"

    def test_nonexistent_returns_none(self):
        """Given unknown term, When find_canonical, Then None."""
        result = find_canonical("nonexistent metric xyz")
        assert result is None

    def test_canonical_name_finds_itself(self):
        """Given an exact canonical name, When find_canonical, Then returns itself."""
        result = find_canonical("Gross profit margin")
        assert result == "Gross profit margin"

    def test_case_insensitive(self):
        """Given case variation, When find_canonical, Then still found."""
        result = find_canonical("roe")
        assert result == "LTM Return on Equity (ROE)"

    def test_contextual_approximation_finds_canonical(self):
        """Given a contextual approximation, When find_canonical, Then finds parent."""
        result = find_canonical("After-tax margin")
        assert result == "Net Profit Margin"

    @pytest.mark.parametrize("synonym,expected_canonical", [
        ("Net margin", "Net Profit Margin"),
        ("NPM", "Net Profit Margin"),
        ("D/E", "Debt-to-Equity"),
        ("Leverage ratio", "Debt-to-Equity"),
        ("Quick ratio", "Quick Ratio"),
        ("Acid-test ratio", "Quick Ratio"),
        ("Current ratio", "Current Ratio"),
        ("Forward P/E", "Forward Price-to-Earnings (P/Est. E)"),
        ("EBITDA margin", "EBITDA Margin"),
    ])
    def test_various_synonyms(self, synonym, expected_canonical):
        """Given various synonyms, When find_canonical, Then correct canonical."""
        result = find_canonical(synonym)
        assert result == expected_canonical


# ═══════════════════════════════════════════════════════════════
# 3. get_true_synonyms() and get_contextual_approximations()
# ═══════════════════════════════════════════════════════════════

class TestGetSynonyms:

    def test_get_true_synonyms(self):
        """Given canonical name, When get_true_synonyms, Then list of true synonyms."""
        syns = get_true_synonyms("Gross profit margin")
        assert isinstance(syns, list)
        assert "Gross margin" in syns
        assert "GPM" in syns

    def test_get_true_synonyms_nonexistent(self):
        """Given unknown canonical, When get_true_synonyms, Then empty list."""
        assert get_true_synonyms("Unknown Metric") == []

    def test_get_contextual_approximations(self):
        """Given canonical name, When get_contextual_approximations, Then list."""
        approx = get_contextual_approximations("Gross profit margin")
        assert isinstance(approx, list)
        assert len(approx) > 0

    def test_get_contextual_approximations_nonexistent(self):
        """Given unknown canonical, When get_contextual_approximations, Then empty list."""
        assert get_contextual_approximations("Unknown") == []

    def test_get_all_synonyms(self):
        """Given canonical, When get_all_synonyms, Then true + contextual combined."""
        all_syns = get_all_synonyms("Gross profit margin")
        true_syns = get_true_synonyms("Gross profit margin")
        approx = get_contextual_approximations("Gross profit margin")
        assert len(all_syns) == len(true_syns) + len(approx)

    def test_get_all_synonyms_nonexistent(self):
        """Given unknown canonical, When get_all_synonyms, Then empty list."""
        assert get_all_synonyms("Unknown") == []


# ═══════════════════════════════════════════════════════════════
# 4. build_synonym_map()
# ═══════════════════════════════════════════════════════════════

class TestBuildSynonymMap:

    def test_returns_all_entries(self):
        """Given build_synonym_map(), When called, Then all 26+ entries."""
        syn_map = build_synonym_map()
        assert len(syn_map) >= 26

    def test_includes_approximations_by_default(self):
        """Given default params, When build_synonym_map, Then includes approximations."""
        syn_map = build_synonym_map()
        gpm_syns = syn_map.get("Gross profit margin", [])
        # Contextual approximation should be included
        all_texts = " ".join(gpm_syns).lower()
        assert "contribution margin" in all_texts

    def test_excludes_approximations_when_false(self):
        """Given include_approximations=False, When build_synonym_map, Then only true synonyms."""
        syn_map = build_synonym_map(include_approximations=False)
        gpm_syns = syn_map.get("Gross profit margin", [])
        true_syns = get_true_synonyms("Gross profit margin")
        assert len(gpm_syns) == len(true_syns)

    def test_map_format(self):
        """Given build_synonym_map(), When checked, Then dict[str, list[str]]."""
        syn_map = build_synonym_map()
        for canonical, syns in syn_map.items():
            assert isinstance(canonical, str)
            assert isinstance(syns, list)
            for s in syns:
                assert isinstance(s, str)


# ═══════════════════════════════════════════════════════════════
# 5. merge_with_user_dictionary()
# ═══════════════════════════════════════════════════════════════

class TestMergeWithUserDictionary:

    def test_merge_new_entries(self):
        """Given user dict with new entries, When merged, Then all included."""
        user = {"Custom Metric": ["Alias A", "Alias B"]}
        merged = merge_with_user_dictionary(user)
        assert "Custom Metric" in merged
        assert "Alias A" in merged["Custom Metric"]
        # Built-in entries still present
        assert "Gross profit margin" in merged

    def test_merge_overlapping_entries(self):
        """Given user dict with existing canonical, When merged, Then synonyms appended."""
        user = {"Gross profit margin": ["My Custom Synonym"]}
        merged = merge_with_user_dictionary(user)
        gpm_syns = merged["Gross profit margin"]
        assert "My Custom Synonym" in gpm_syns
        assert "Gross margin" in gpm_syns  # original still there

    def test_merge_deduplication(self):
        """Given user dict with duplicate synonym, When merged, Then no duplication."""
        user = {"Gross profit margin": ["Gross margin"]}  # already exists
        merged = merge_with_user_dictionary(user)
        gpm_syns = merged["Gross profit margin"]
        count = sum(1 for s in gpm_syns if s.lower() == "gross margin")
        assert count == 1

    def test_merge_empty_user_dict(self):
        """Given empty user dict, When merged, Then same as built-in."""
        merged = merge_with_user_dictionary({})
        builtin = build_synonym_map()
        assert len(merged) == len(builtin)

    def test_merge_respects_include_approximations(self):
        """Given include_approximations=False, When merged, Then no approximations."""
        user = {"Custom": ["A"]}
        merged = merge_with_user_dictionary(user, include_approximations=False)
        # Should not include contextual approximations from built-in
        gpm_syns = merged.get("Gross profit margin", [])
        true_only = get_true_synonyms("Gross profit margin")
        assert len(gpm_syns) == len(true_only)
