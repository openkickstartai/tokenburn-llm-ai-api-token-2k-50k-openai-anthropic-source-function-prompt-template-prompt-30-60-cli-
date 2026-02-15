"""Tests for TokenBurn — LLM cost attribution engine."""
import os
import pytest
from tokenburn import TokenBurn, BudgetExceededError, hash_prompt, MODEL_PRICING

DB = "/tmp/test_tokenburn.duckdb"


@pytest.fixture(autouse=True)
def clean_db():
    for f in [DB, DB + ".wal"]:
        if os.path.exists(f):
            os.remove(f)
    yield
    for f in [DB, DB + ".wal"]:
        if os.path.exists(f):
            os.remove(f)


def test_cost_computation_accuracy():
    tb = TokenBurn(db_path=DB)
    cost = tb.compute_cost("gpt-4o-mini", 1000, 500)
    expected = (1000 * 0.15 + 500 * 0.60) / 1_000_000
    assert abs(cost - expected) < 1e-10
    cost_gpt4 = tb.compute_cost("gpt-4", 1000, 500)
    assert cost_gpt4 > cost * 100, "gpt-4 should be >100x more expensive than gpt-4o-mini"


def test_unknown_model_uses_default_pricing():
    tb = TokenBurn(db_path=DB)
    cost = tb.compute_cost("some-future-model", 1000, 500)
    expected = (1000 * 10.0 + 500 * 30.0) / 1_000_000
    assert abs(cost - expected) < 1e-10


def test_record_and_report_by_model():
    tb = TokenBurn(db_path=DB)
    tb.record("gpt-4o", 500, 200, "aaa111")
    tb.record("gpt-4o", 800, 300, "bbb222")
    tb.record("gpt-4o-mini", 1000, 400, "ccc333")
    assert tb.total_spent() > 0
    df = tb.report(group_by="model")
    assert len(df) == 2
    assert "total_cost_usd" in df.columns
    assert df["total_cost_usd"].sum() == pytest.approx(tb.total_spent(), abs=1e-6)


def test_budget_enforcement_blocks_when_exceeded():
    tb = TokenBurn(db_path=DB, budget_usd=0.0001)
    tb.record("gpt-4", 10000, 5000, "big_call")
    with pytest.raises(BudgetExceededError, match="exceeded"):
        tb.check_budget()


def test_budget_passes_when_under_limit():
    tb = TokenBurn(db_path=DB, budget_usd=999.0)
    tb.record("gpt-4o-mini", 100, 50, "tiny")
    tb.check_budget()  # must not raise


def test_no_budget_never_raises():
    tb = TokenBurn(db_path=DB, budget_usd=None)
    tb.record("gpt-4", 999999, 999999, "huge")
    tb.check_budget()  # budget_usd=None means no enforcement


def test_duplicate_detection_finds_repeated_prompts():
    tb = TokenBurn(db_path=DB)
    for _ in range(5):
        tb.record("gpt-4o", 500, 200, "same_hash")
    tb.record("gpt-4o", 500, 200, "unique_hash")
    dupes = tb.find_duplicates()
    assert len(dupes) == 1
    assert int(dupes.iloc[0]["cnt"]) == 5
    assert dupes.iloc[0]["wasted_cost"] > 0


def test_optimize_recommends_downgrade_and_cache():
    tb = TokenBurn(db_path=DB)
    for i in range(10):
        tb.record("gpt-4", 2000, 1000, f"hash_{i % 3}")
    recs = tb.optimize()
    types = [r["type"] for r in recs]
    assert "model_downgrade" in types
    assert "semantic_cache" in types
    dg = next(r for r in recs if r["type"] == "model_downgrade")
    assert dg["alternative"] == "gpt-4o"
    assert dg["savings_pct"] > 80


def test_hash_prompt_deterministic():
    h1 = hash_prompt([{"role": "user", "content": "hello"}])
    h2 = hash_prompt([{"role": "user", "content": "hello"}])
    h3 = hash_prompt([{"role": "user", "content": "world"}])
    assert h1 == h2
    assert h1 != h3
    assert len(h1) == 12


def test_record_returns_cost():
    tb = TokenBurn(db_path=DB)
    cost = tb.record("gpt-4o", 1000, 500, "ret_test")
    expected = tb.compute_cost("gpt-4o", 1000, 500)
    assert cost == pytest.approx(expected, abs=1e-10)
