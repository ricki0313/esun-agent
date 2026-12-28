# E.SUN Agent · portfolio research in Python

Turn a dated snapshot of prices, evidence and current holdings into an auditable whole-lot trade plan. Inspect the candidate list, compare five reviewers' decisions and replay a saved plan offline. Python 3.11+ runs the package without third-party runtime dependencies.

**Normal trading is the default.** Use `final` to suspend every purchase, including additions and core top-ups. Both policies use the same eligibility evidence, fee calculations, portfolio limits and independent order checks. Examples are synthetic. This tool has no broker connection or automatic submission.

## Competition results

[**Read the project report**](docs/E.SUN_AI_Agent_Final_Report.pdf) · [Download PDF](https://github.com/ricki0313/esun-agent/raw/main/docs/E.SUN_AI_Agent_Final_Report.pdf) · Traditional Chinese · 18 pages

In the **2026 AI CUP E.SUN AI Challenge**, our team managed a simulated portfolio of Taiwanese stocks. We submitted 24 daily plans across 24 trading days (October 27–November 27, 2026).

| Category | Final rank / registered teams |
|---|---:|
| Overall Ranking | **112 / 659** |
| Student Division Ranking | **90 / 399** |

Ranks reflect the preliminary round’s closing standings. The counts above include all registered teams. Section 1 of the report gives the counts of teams that qualified for a rank.

| Portfolio metric | Result |
|---|---:|
| Initial capital | NT$1,000,000,000 |
| Ending value | ≈ NT$847,000,000 |
| Cumulative return after trading costs | −15.30% |
| Maximum drawdown | −19.17% |
| Simulated trade executions | 152 |

The portfolio trailed the TAIEX (−14.62%) by 0.68 percentage points, with a maximum drawdown 4.22 percentage points smaller than the index’s. We chose the TAIEX as a benchmark for this analysis. The competition ranked teams by ending portfolio value.

![Cumulative returns from a common October 22 baseline through November 27, 2026. The portfolio finished at −15.30% and the TAIEX at −14.62%.](docs/cumulative-return.png)

### Competition workflow

Before each trading session, the system froze the available data, ranked 150 stocks and passed the candidates to five AI reviewers. A rules-based trading module calculated whole-lot orders. The team reviewed the plan before submitting it manually.

![Account, market and team inputs flow through a dated snapshot, stock selection, five AI roles, trade sizing and risk checks to a manually submitted plan.](docs/system-architecture.png)

The report describes the competition system. This repository ships a standalone planner with synthetic examples and support for user-supplied data.

**Report clarification (section 3.2).** The PDF describes a percentage change in margin financing. The code used the five-session change in shares (ending balance minus starting balance), assigning lower scores to larger increases.

## Try both modes

Run from the checkout. Each command that writes a file requires an unused filename.

```sh
python -B -m quant_agent --case hold
python -B -m quant_agent --case hold --mode final
python -B -m quant_agent --case hold --example regular.json
python -B -m quant_agent --input regular.json --out regular-plan.json
python -B -m quant_agent --input regular.json --verify regular-plan.json
python -B -m quant_agent --case hold --mode final --example protected.json
python -B -m quant_agent --input protected.json --mode final --out protected-plan.json
python -B -m quant_agent --input protected.json --verify protected-plan.json
```

| Same synthetic holdings | Normal | Final |
|---|---|---|
| Ranked exit | Sell 37,000 shares of 8001 | Keep 8001 under Plan B at the 20-position floor |
| Purchases | Add 23,000 of 8009, open 35,000 of 8010 and 25,000 of 8020 | None |
| Projected holdings | 21 | 20 |
| Estimated fees and tax | 28,200 | 0 |

Try `--case exit` for a larger starting portfolio, `--case cap` for minimum whole-lot core repair or `--case low --mode final` for a below-range warning. `--case rotate` is a separate synthetic exercise with illustrative sizing. It cannot be used with imported data or final mode.

## Select a policy

For imported data, set the top-level field `"mode": "normal"` or `"mode": "final"` in the snapshot. The optional CLI mode on import asserts the expected setting and refuses a mismatch. Use the CLI flag directly for examples. A snapshot without a mode defaults to normal. **When upgrading from 0.3, set final explicitly before using an older snapshot if you want purchases blocked.** Earlier records must be replayed with the original release. Changing the mode or input bytes invalidates the matching record.

See [the configuration examples](examples/MODES.md). Use `--trace` to expand console output. The saved plan always contains the full review trail. Store user snapshots and plans outside this checkout.

## Install the CLI

```sh
python -m venv .venv
# macOS or Linux
. .venv/bin/activate
# Windows PowerShell users can instead run .\.venv\Scripts\Activate.ps1
python -m pip install .
quant-agent --case cap
```

The runtime uses only the Python standard library. Packaging needs setuptools and wheel. For an air-gapped installation, build once with `python -m pip wheel --no-deps -w dist .`, transfer the wheel, then run `python -m pip install --no-index --no-deps path/to/wheel.whl` with its actual filename. The optional source compatibility modules in `src/` are outside the wheel.

## Supply your own portfolio

Start from `--example` and follow [the input contract](DATA_FORMAT.md). Replace the entire snapshot, including benchmark weights, dated adjusted prices, unadjusted execution prices, eligibility evidence and your reconciled portfolio. There is no automatic data download. Use one consistent information cutoff.

```python
from pathlib import Path
from quant_agent.planning import plan_batch

plan = plan_batch(Path("regular.json").read_bytes())
print(plan["status"], plan["metrics"]["cash_ratio"])
for row in plan["decisions"]:
    print(row["ticker"], row["reason"], row["shares_before"], row["shares_after"])
```

- Normal mode requires prepared research scores for ordinary purchases. It considers Top 15 entries first and uses ranks 16–35 only to fill remaining vacancies to 21. A qualifying holding can be increased. A reviewer can veto a pending purchase. It cannot convert an addition into a sale.
- Final mode prohibits all purchases. Both modes independently check ordinary exits beyond rank 35 after five completed sessions. Plan B protects the 20-position floor. A core breach above 24% requires the minimum whole-lot reduction after costs.
- The engine checks ordinary and high-volatility caps, sectors, cash and Active Share. Unsupported exceptional actions stop for evidence review. See [architecture and policy](ARCHITECTURE.md).
- `NO_TRADE`, `REVIEW_SALES` and `REVIEW_ORDERS` are projections. Resolve any errors before acting. A plan does not establish historical performance or executed trades.

## Optional external AI reviewer

Offline mode selects the first permitted option deterministically in each portfolio review stage. To exercise a real model, choose a trusted HTTPS Chat Completions endpoint that accepts JSON object responses and `max_completion_tokens`. Configure `QUANT_AGENT_ENDPOINT` with the complete request URL, `QUANT_AGENT_MODEL` with an explicit model ID, and inject `QUANT_AGENT_TOKEN` through your local secret manager. The application reads the process environment. It does not load dotenv files. Keep secrets out of the project, shell history and CI.

```sh
# Network and possible usage charges. Use only with the account owner's approval.
quant-agent --case rotate --live-review
quant-agent --input snapshot.json --out reviewed.json --live-review --share-inputs
# Replay is always local
quant-agent --input snapshot.json --verify reviewed.json
```

The second command transmits selected identifiers, prices, share counts, holding ages, signals, evidence references, projected exposures and prior choices. Inspect the offline plan's `roles` before opting in. Never use confidential data without permission. Run one of the live examples at a time. Each invocation allows at most five sequential requests, one per role, 120-second connection timeout, output cap 8,192 tokens per request, no retry or fallback. Check model compatibility, input length and provider spending limits yourself. There is no built-in monetary budget. A rejected response or a request for manual review can still incur costs. Usage reflects fields returned by the provider and can be incomplete. Use provider billing records to reconcile failed runs.

## Verification

```sh
python -B -m unittest discover -s tests -p "test_public*.py" -v
# Optional extended suite from a source checkout
python -m pip install ".[legacy-tests]"
python -m pytest -q tests
```

CI exercises source tests and installs the wheel into a second environment. Test transports are simulated. See [publication checklist](PUBLISH_CHECKLIST.md) for release and licensing status. This repository does not distribute historical portfolios, licensed market feeds or model answers.

## License and attribution

Copyright (c) 2026 esun-agent contributors. The source code, documentation and synthetic examples in this repository are available under the [MIT License](LICENSE). Preserve the copyright and permission notices when redistributing the software.

This independent project has no affiliation with or endorsement by the competition organizer. Names and trademarks belong to their owners. Users supply their own data and are responsible for the terms of any external data or model services.
