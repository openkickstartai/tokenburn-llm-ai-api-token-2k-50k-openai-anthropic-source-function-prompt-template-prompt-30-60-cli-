# 🔥 TokenBurn — LLM API Cost Attribution & Budget Gating Engine

Track every OpenAI/Anthropic API call to `source:function:prompt_template`. Set token budgets. Auto-generate optimization plans that save 30-60%.

## 🚀 Quick Start

```bash
pip install -r requirements.txt
```

### Instrument your code (2 lines)

```python
from tokenburn import TokenBurn, hash_prompt

tb = TokenBurn(budget_usd=500.0)  # optional budget gate

# After each LLM call, record it:
response = openai_client.chat.completions.create(model="gpt-4o", messages=msgs)
tb.record(
    model="gpt-4o",
    input_tokens=response.usage.prompt_tokens,
    output_tokens=response.usage.completion_tokens,
    prompt_hash=hash_prompt(msgs),
    duration_ms=elapsed,
)

# Budget gate — raises BudgetExceededError if over limit
tb.check_budget()
```

### CLI Reports

```bash
python cli.py report --by function_name   # cost by function
python cli.py report --by model            # cost by model
python cli.py optimize                     # get savings recommendations
python cli.py status                       # quick spending summary
```

### Example output

```
⬇️  Downgrade gpt-4 → gpt-4o: ~86.1% savings ($42.30 current)
💾  Add caching for 23 duplicate patterns: save $18.72
```

## 📊 Why TokenBurn Saves You Money

| Problem | How TokenBurn Fixes It | Typical Savings |
|---|---|---|
| No idea which function burns tokens | Code-level attribution to file:function:line | Visibility → action |
| Using GPT-4 where GPT-4o-mini works | Auto model downgrade recommendations | 80-95% per call |
| Same prompt sent repeatedly | Duplicate detection → semantic cache | 40-70% on repeat calls |
| No budget limits | Budget gating with BudgetExceededError | Prevents bill shock |
| Monthly surprise bills | Real-time spend tracking | Full control |

## 💰 Pricing

| Feature | Free | Pro ($49/mo) | Enterprise ($499/mo) |
|---|---|---|---|
| Cost attribution (file/function) | ✅ | ✅ | ✅ |
| CLI reports | ✅ | ✅ | ✅ |
| Budget gating | ✅ | ✅ | ✅ |
| DuckDB local storage | ✅ | ✅ | ✅ |
| Models tracked | 3 | Unlimited | Unlimited |
| Optimization recommendations | Basic | Full + prompt-level | Full + custom rules |
| Duplicate/cache detection | Top 5 | Unlimited | Unlimited |
| History retention | 7 days | 1 year | Unlimited |
| Slack/webhook alerts | ❌ | ✅ | ✅ |
| Team dashboards (SaaS) | ❌ | ✅ | ✅ |
| Per-tenant / chargeback reports | ❌ | ❌ | ✅ |
| GitHub Actions PR cost gate | ❌ | ❌ | ✅ |
| SSO / SAML / audit trail | ❌ | ❌ | ✅ |
| Priority support | ❌ | Email | Dedicated Slack |

**ROI**: Teams spending $2K-50K/mo on LLM APIs typically save 30-60% in the first month — that's $600-$30,000 saved vs. a $49-$499 subscription.

## 🏗️ Architecture

```
Your Code → tb.record() → DuckDB (local) → CLI reports/optimize
                ↓
         check_budget() → BudgetExceededError (if over limit)
```

## License

BSL 1.1 — Free for teams <$5K/mo LLM spend. Commercial license required above.
