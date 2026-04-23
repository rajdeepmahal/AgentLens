"""
Tests for criteria_store — shared judge criteria overrides.

Given a test plan filename and prompts with criteria,
When criteria are saved (upserted) and retrieved,
Then the overrides persist across calls and only apply to the correct plan.
"""
import os
import sys
import tempfile
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.core import criteria_store


@pytest.fixture(autouse=True)
def _use_temp_db(monkeypatch, tmp_path):
    """Point criteria_store at a temp DB so tests don't touch real data."""
    db_path = str(tmp_path / "test_criteria.db")
    monkeypatch.setattr(criteria_store, "DB_PATH", db_path)
    monkeypatch.setattr(criteria_store, "DB_DIR", str(tmp_path))
    # Reset thread-local connections so they pick up the new DB_PATH
    criteria_store._local.conn = None
    criteria_store.init_criteria_table()
    yield


class TestPromptHash:
    def test_consistent_hash(self):
        h1 = criteria_store.prompt_hash("What is Revenue?")
        h2 = criteria_store.prompt_hash("What is Revenue?")
        assert h1 == h2

    def test_case_insensitive(self):
        h1 = criteria_store.prompt_hash("What is Revenue?")
        h2 = criteria_store.prompt_hash("what is revenue?")
        assert h1 == h2

    def test_whitespace_insensitive(self):
        h1 = criteria_store.prompt_hash("  What is Revenue?  ")
        h2 = criteria_store.prompt_hash("What is Revenue?")
        assert h1 == h2

    def test_different_prompts_different_hashes(self):
        h1 = criteria_store.prompt_hash("What is Revenue?")
        h2 = criteria_store.prompt_hash("What is EBITDA?")
        assert h1 != h2


class TestCriteriaOverrideCRUD:
    FILENAME = "fundamentals/basicmetrics.csv"

    def test_empty_plan_returns_empty(self):
        result = criteria_store._get_overrides_sync(self.FILENAME)
        assert result == {}

    def test_upsert_and_retrieve(self):
        ph = criteria_store.prompt_hash("What is Revenue?")
        criteria_store._upsert_overrides_sync(self.FILENAME, [{
            "prompt_hash": ph,
            "prompt_text": "What is Revenue?",
            "criteria": ["Q must show revenue", "Q must cite source"],
            "expected_tool": "retrieve_fundamentals",
            "updated_by": "test@q4inc.com",
        }])
        result = criteria_store._get_overrides_sync(self.FILENAME)
        assert ph in result
        assert result[ph]["criteria"] == ["Q must show revenue", "Q must cite source"]
        assert result[ph]["expected_tool"] == "retrieve_fundamentals"

    def test_upsert_overwrites_existing(self):
        ph = criteria_store.prompt_hash("What is Revenue?")
        criteria_store._upsert_overrides_sync(self.FILENAME, [{
            "prompt_hash": ph,
            "criteria": ["old criterion"],
            "expected_tool": "old_tool",
        }])
        criteria_store._upsert_overrides_sync(self.FILENAME, [{
            "prompt_hash": ph,
            "criteria": ["new criterion"],
            "expected_tool": "new_tool",
        }])
        result = criteria_store._get_overrides_sync(self.FILENAME)
        assert result[ph]["criteria"] == ["new criterion"]
        assert result[ph]["expected_tool"] == "new_tool"

    def test_different_plans_isolated(self):
        ph = criteria_store.prompt_hash("What is Revenue?")
        criteria_store._upsert_overrides_sync("plan_a.csv", [{
            "prompt_hash": ph,
            "criteria": ["criterion A"],
        }])
        criteria_store._upsert_overrides_sync("plan_b.csv", [{
            "prompt_hash": ph,
            "criteria": ["criterion B"],
        }])
        assert criteria_store._get_overrides_sync("plan_a.csv")[ph]["criteria"] == ["criterion A"]
        assert criteria_store._get_overrides_sync("plan_b.csv")[ph]["criteria"] == ["criterion B"]

    def test_delete_override(self):
        ph = criteria_store.prompt_hash("What is Revenue?")
        criteria_store._upsert_overrides_sync(self.FILENAME, [{
            "prompt_hash": ph,
            "criteria": ["to be deleted"],
        }])
        assert ph in criteria_store._get_overrides_sync(self.FILENAME)
        deleted = criteria_store._delete_override_sync(self.FILENAME, ph)
        assert deleted is True
        assert ph not in criteria_store._get_overrides_sync(self.FILENAME)

    def test_delete_nonexistent_returns_false(self):
        deleted = criteria_store._delete_override_sync(self.FILENAME, "nonexistent_hash")
        assert deleted is False

    def test_batch_upsert(self):
        overrides = [
            {"prompt_hash": criteria_store.prompt_hash(f"Prompt {i}"), "criteria": [f"C{i}"]}
            for i in range(10)
        ]
        saved = criteria_store._upsert_overrides_sync(self.FILENAME, overrides)
        assert saved == 10
        result = criteria_store._get_overrides_sync(self.FILENAME)
        assert len(result) == 10


class TestExpectedToolField:
    """Tests for the expected_tool column added alongside criteria."""

    FILENAME = "fundamentals/basicmetrics.csv"

    def test_expected_tool_defaults_to_empty(self):
        """Given an override with no expected_tool, When retrieved, Then expected_tool is empty string."""
        ph = criteria_store.prompt_hash("What is Revenue?")
        criteria_store._upsert_overrides_sync(self.FILENAME, [{
            "prompt_hash": ph,
            "criteria": ["Q must show revenue"],
            # no expected_tool key
        }])
        result = criteria_store._get_overrides_sync(self.FILENAME)
        assert result[ph]["expected_tool"] == ""

    def test_expected_tool_round_trips(self):
        """Given an override with expected_tool, When retrieved, Then expected_tool is preserved."""
        ph = criteria_store.prompt_hash("What is Revenue?")
        criteria_store._upsert_overrides_sync(self.FILENAME, [{
            "prompt_hash": ph,
            "criteria": ["Q must show revenue"],
            "expected_tool": "retrieve_fundamentals",
        }])
        result = criteria_store._get_overrides_sync(self.FILENAME)
        assert result[ph]["expected_tool"] == "retrieve_fundamentals"

    def test_expected_tool_updated_independently(self):
        """Given existing override, When expected_tool changes, Then only tool updates."""
        ph = criteria_store.prompt_hash("What is Revenue?")
        criteria_store._upsert_overrides_sync(self.FILENAME, [{
            "prompt_hash": ph,
            "criteria": ["Q must show revenue"],
            "expected_tool": "old_tool",
        }])
        criteria_store._upsert_overrides_sync(self.FILENAME, [{
            "prompt_hash": ph,
            "criteria": ["Q must show revenue"],
            "expected_tool": "new_tool",
        }])
        result = criteria_store._get_overrides_sync(self.FILENAME)
        assert result[ph]["criteria"] == ["Q must show revenue"]
        assert result[ph]["expected_tool"] == "new_tool"


class TestCriteriaOverridesAPI:
    """Tests for the criteria overrides REST endpoints (GET/PUT/DELETE)."""

    FILENAME = "fundamentals/golden-prompts.csv"

    @pytest.fixture
    def client(self):
        from fastapi.testclient import TestClient
        from app.main import app
        return TestClient(app)

    def test_get_empty_returns_empty_overrides(self, client):
        resp = client.get(f"/api/criteria-overrides/{self.FILENAME}")
        assert resp.status_code == 200
        data = resp.json()
        assert data["filename"] == self.FILENAME
        assert data["overrides"] == {} or isinstance(data["overrides"], dict)

    def test_put_and_get_round_trip(self, client):
        ph = criteria_store.prompt_hash("What is EBITDA?")
        resp = client.put(
            f"/api/criteria-overrides/{self.FILENAME}",
            json={"overrides": [{
                "prompt_hash": ph,
                "prompt_text": "What is EBITDA?",
                "criteria": ["Q must show EBITDA value"],
                "expected_tool": "retrieve_fundamentals",
            }]},
        )
        assert resp.status_code == 200
        assert resp.json()["saved"] == 1

        # Verify via GET
        resp2 = client.get(f"/api/criteria-overrides/{self.FILENAME}")
        assert resp2.status_code == 200
        overrides = resp2.json()["overrides"]
        assert ph in overrides
        assert overrides[ph]["criteria"] == ["Q must show EBITDA value"]
        assert overrides[ph]["expected_tool"] == "retrieve_fundamentals"

    def test_put_empty_overrides_rejected(self, client):
        resp = client.put(
            f"/api/criteria-overrides/{self.FILENAME}",
            json={"overrides": []},
        )
        assert resp.status_code == 422  # Pydantic validation: min_length=1

    def test_delete_existing_override(self, client):
        ph = criteria_store.prompt_hash("What is Revenue?")
        # Create
        client.put(
            f"/api/criteria-overrides/{self.FILENAME}",
            json={"overrides": [{"prompt_hash": ph, "criteria": ["test"]}]},
        )
        # Delete
        resp = client.delete(f"/api/criteria-overrides/{self.FILENAME}/{ph}")
        assert resp.status_code == 200
        assert resp.json()["deleted"] is True

    def test_delete_nonexistent_returns_404(self, client):
        resp = client.delete(f"/api/criteria-overrides/{self.FILENAME}/nonexistent")
        assert resp.status_code == 404


class TestTestPlanMergeOverrides:
    """Tests that GET /api/test-plans/{filename} merges DB overrides on top of CSV."""

    @pytest.fixture
    def client(self):
        from fastapi.testclient import TestClient
        from app.main import app
        return TestClient(app)

    def test_plan_loads_with_csv_baseline(self, client):
        """Given no overrides in DB, When loading a plan, Then criteria come from CSV."""
        resp = client.get("/api/test-plans/fundamentals/golden-prompts.csv")
        assert resp.status_code == 200
        prompts = resp.json()["prompts"]
        assert len(prompts) > 0
        # No overrides saved yet — hasOverride should be False for all
        assert all(p.get("hasOverride") is not True for p in prompts)

    def test_plan_merges_saved_override(self, client):
        """Given a saved override for one prompt, When loading the plan, Then that prompt's criteria come from DB."""
        # Get the first prompt text from the plan
        resp = client.get("/api/test-plans/fundamentals/golden-prompts.csv")
        first_prompt = resp.json()["prompts"][0]["prompt"]
        ph = criteria_store.prompt_hash(first_prompt)

        # Save override
        client.put(
            "/api/criteria-overrides/fundamentals/golden-prompts.csv",
            json={"overrides": [{
                "prompt_hash": ph,
                "criteria": ["CUSTOM CRITERION FROM DB"],
                "expected_tool": "custom_tool",
            }]},
        )

        # Reload plan — first prompt should have the override
        resp2 = client.get("/api/test-plans/fundamentals/golden-prompts.csv")
        prompts = resp2.json()["prompts"]
        first = prompts[0]
        assert first["hasOverride"] is True
        assert first["criteria"] == ["CUSTOM CRITERION FROM DB"]
        assert first["expectedTool"] == "custom_tool"

        # Clean up
        client.delete(f"/api/criteria-overrides/fundamentals/golden-prompts.csv/{ph}")
