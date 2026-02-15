"""TokenBurn — LLM API cost attribution & budget gating engine."""
import hashlib
import inspect
from datetime import datetime
from typing import Optional

import duckdb

# USD per 1M tokens: (input, output)
MODEL_PRICING = {
    "gpt-4": (30.0, 60.0), "gpt-4-turbo": (10.0, 30.0),
    "gpt-4o": (2.50, 10.0), "gpt-4o-mini": (0.15, 0.60),
    "gpt-3.5-turbo": (0.50, 1.50), "o1": (15.0, 60.0),
    "o1-mini": (3.0, 12.0), "o3-mini": (1.10, 4.40),
    "claude-3-opus-20240229": (15.0, 75.0),
    "claude-3-sonnet-20240229": (3.0, 15.0),
    "claude-3-haiku-20240307": (0.25, 1.25),
    "claude-3-5-sonnet-20241022": (3.0, 15.0),
    "claude-3-5-haiku-20241022": (1.0, 5.0),
}

DOWNGRADE_MAP = {
    "gpt-4": "gpt-4o", "gpt-4-turbo": "gpt-4o", "gpt-4o": "gpt-4o-mini",
    "o1": "o1-mini", "o1-mini": "o3-mini",
    "claude-3-opus-20240229": "claude-3-5-sonnet-20241022",
    "claude-3-sonnet-20240229": "claude-3-haiku-20240307",
    "claude-3-5-sonnet-20241022": "claude-3-5-haiku-20241022",
}


class BudgetExceededError(Exception):
    """Raised when LLM spend exceeds the configured budget."""


def hash_prompt(messages) -> str:
    """Deterministic 12-char hash of prompt content for dedup detection."""
    return hashlib.md5(str(messages).encode()).hexdigest()[:12]


class TokenBurn:
    """Core cost-tracking engine backed by DuckDB."""

    def __init__(self, db_path: str = "tokenburn.duckdb", budget_usd: Optional[float] = None):
        self.db = duckdb.connect(db_path)
        self.budget_usd = budget_usd
        self.db.execute(
            """CREATE TABLE IF NOT EXISTS calls (
            ts TIMESTAMP, model VARCHAR, input_tokens INT, output_tokens INT,
            cost_usd DOUBLE, source_file VARCHAR, function_name VARCHAR,
            line_no INT, prompt_hash VARCHAR, duration_ms DOUBLE)"""
        )

    def compute_cost(self, model: str, input_tokens: int, output_tokens: int) -> float:
        """Calculate USD cost for a single call."""
        p = MODEL_PRICING.get(model, (10.0, 30.0))
        return (input_tokens * p[0] + output_tokens * p[1]) / 1_000_000

    def _caller(self) -> tuple:
        for f in inspect.stack()[2:]:
            if "tokenburn" not in f.filename.lower():
                return f.filename.split("/")[-1], f.function, f.lineno
        return ("unknown", "unknown", 0)

    def check_budget(self):
        """Raise BudgetExceededError if cumulative spend >= budget."""
        if self.budget_usd is None:
            return
        spent = self.total_spent()
        if spent >= self.budget_usd:
            raise BudgetExceededError(
                f"Budget ${self.budget_usd:.2f} exceeded (${spent:.4f} spent)"
            )

    def record(self, model, input_tokens, output_tokens, prompt_hash, duration_ms=0.0):
        """Record one LLM API call. Returns cost in USD."""
        cost = self.compute_cost(model, input_tokens, output_tokens)
        sf, fn, ln = self._caller()
        self.db.execute(
            "INSERT INTO calls VALUES(?,?,?,?,?,?,?,?,?,?)",
            [datetime.utcnow(), model, input_tokens, output_tokens,
             cost, sf, fn, ln, prompt_hash, duration_ms],
        )
        return cost

    def total_spent(self) -> float:
        return self.db.execute("SELECT COALESCE(SUM(cost_usd),0) FROM calls").fetchone()[0]

    def report(self, group_by="function_name", limit=20):
        """Cost breakdown as a pandas DataFrame."""
        valid = {"function_name", "source_file", "model", "prompt_hash"}
        col = group_by if group_by in valid else "function_name"
        return self.db.execute(
            f"""SELECT {col}, COUNT(*) as calls,
            SUM(input_tokens) as in_tokens, SUM(output_tokens) as out_tokens,
            ROUND(SUM(cost_usd),6) as total_cost_usd
            FROM calls GROUP BY {col} ORDER BY total_cost_usd DESC LIMIT {limit}"""
        ).fetchdf()

    def find_duplicates(self):
        """Find repeated prompt hashes — cache opportunities."""
        return self.db.execute(
            """SELECT prompt_hash, COUNT(*) as cnt,
            ROUND(SUM(cost_usd) - MIN(cost_usd), 6) as wasted_cost
            FROM calls GROUP BY prompt_hash HAVING cnt > 1
            ORDER BY wasted_cost DESC LIMIT 20"""
        ).fetchdf()

    def optimize(self):
        """Generate actionable cost-reduction recommendations."""
        recs = []
        by_model = self.db.execute(
            "SELECT model, COUNT(*) as n, SUM(cost_usd) as cost "
            "FROM calls GROUP BY model ORDER BY cost DESC"
        ).fetchdf()
        for _, row in by_model.iterrows():
            alt = DOWNGRADE_MAP.get(row["model"])
            if alt:
                cur = MODEL_PRICING.get(row["model"], (10.0, 30.0))
                alt_p = MODEL_PRICING.get(alt, cur)
                save = (1 - (alt_p[0] + alt_p[1]) / (cur[0] + cur[1])) * 100
                recs.append({"type": "model_downgrade", "model": row["model"],
                    "alternative": alt, "current_cost": round(float(row["cost"]), 4),
                    "savings_pct": round(save, 1)})
        dupes = self.find_duplicates()
        if len(dupes) > 0:
            recs.append({"type": "semantic_cache",
                "duplicate_groups": int(len(dupes)),
                "cacheable_savings": round(float(dupes["wasted_cost"].sum()), 4)})
        return recs
