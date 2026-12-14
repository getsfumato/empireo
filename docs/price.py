"""Run with python docs/price.py docs/price.example.json. Dollar amounts are USD."""
import json
import sys
from decimal import Decimal
from pathlib import Path


def report(data):
    margin = Decimal(data["target_margin"])
    fee = Decimal(data["fee_fraction"])
    fixed = Decimal(data["fixed_fee"])
    if margin < 0 or fee < 0 or fixed < 0 or margin + fee >= 1:
        raise ValueError("invalid margin or fees")
    for plan, usage in data["usage"].items():
        costs = {unit: Decimal(amount) * Decimal(data["rates"][unit]) for unit, amount in usage.items()}
        for scenario, multiplier in data["scenarios"].items():
            cost = sum(value * Decimal(multiplier.get(unit, "1")) for unit, value in costs.items())
            price = (cost + fixed) / (1 - margin - fee)
            yield {"plan": plan, "scenario": scenario, "cost": str(cost), "target_price": str(price)}


if __name__ == "__main__":
    print(json.dumps(list(report(json.loads(Path(sys.argv[1]).read_text()))), indent=2))
