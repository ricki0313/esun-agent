# Mode and data examples

Run this in an empty working directory after installing the wheel. To build the same input in both modes, generate the market once and change only the policy key.

```python
import json
from pathlib import Path
from quant_agent.importer import example
from quant_agent.planning import plan_batch

market = example("hold")
for mode in ("normal", "final"):
    market["mode"] = mode
    raw = json.dumps(market, allow_nan=False).encode()
    with Path(f"{mode}.json").open("xb") as file:
        file.write(raw)
    plan = plan_batch(raw)
    print(mode, plan["status"], plan["metrics"]["holdings"])
    for trade in plan["orders"]:
        print(trade["ticker"], trade["side"], trade["shares"])
```

Create a recorded local plan from these files.

```sh
quant-agent --input normal.json --mode normal --out normal-plan.json
quant-agent --input final.json --mode final --out final-plan.json
quant-agent --input final.json --verify final-plan.json
```

For an ordinary name the optional research block is a prepared input, distinct from the screener rank. Use the actual three-session mean ending on the trade date, or null if incomplete. Never impute a high score to bypass a gate.

```json
{
  "research": {
    "score": 0.65,
    "mean3": 0.55
  }
}
```

The snippet belongs inside a single security's market row. Generate complete samples with `--example`. To review a new day, update the entire market, event evidence, benchmarks and actual account before making a plan. Missing or unknown cost stays null. Do not treat a prior plan as settlement.
