import json
from decimal import Decimal
from pathlib import Path

PRICING = json.loads(Path(__file__).with_name("prices.json").read_text())


def estimate(model, input_tokens, output_tokens, date):
    tariff = PRICING.get(model)
    if not tariff or date < tariff["effective"] or input_tokens is None or output_tokens is None:
        return None
    return (Decimal(tariff["input"]) * input_tokens + Decimal(tariff["output"]) * output_tokens) / 1_000_000


def target_stats(results):
    fields = ("latency_ms", "input_tokens", "output_tokens", "estimated_cost")
    stats = {}
    for field in fields:
        values = [row.get("usage", {}).get(field) for row in results]
        total = sum(values) if values and all(v is not None for v in values) else None
        stats[field] = total / len(values) if total is not None and field == "latency_ms" else total
    return stats
