# Snapshot and result formats

Generate a working, complete input with `python -m quant_agent --example sample.json`. Use UTF-8 JSON. Each object has exactly the fields shown in the generated sample. Reject duplicated keys, invalid numbers and unknown fields. Load only trusted local inputs with reviewed evidence.

## market-v1

| Field | Meaning |
|---|---|
| `mode` | `normal` by default, or `final` for a complete purchase ban. Never infer it from the wall clock. |
| `format` | Literal `market-v1` |
| `as_of`, `trade_date` | Prior completed session and intended session, in ISO date order. Check the calendar and cutoff externally. |
| `core` | One instrument ID in the universe. It need not be held. Use strings to preserve leading zeros. |
| `account` | Tradable `nav`, available `cash` and `positions`. Supply money and unadjusted prices as plain decimal strings up to eight decimal places. |
| `market` | Object keyed by 150 unique security IDs. Include all held names. |
| `benchmarks` | Exactly 30 IDs, each mapping at least 15 security IDs to positive numeric fractions of NAV. Total at most 1 per basket. Use the same date and units as the portfolio. Overseas keys use supported market namespaces such as `US:ABC`. |
| `retention_priority` | Reviewed non-core holdings, first retained first. Leave empty if all or none of the eligible exits must be deferred. A subset requires coverage of every eligible name. |
| `night` | Use null if unknown. Otherwise supply `history` with 20 prior session returns, `latest`, `sector` and `adr` as fractions. The sector index and ADR must correspond to the applicable market session. Use matched futures references and omit non-trading days. |

Each position has integer `shares` in positive multiples of 1,000, integer `age` in completed trading sessions, and either a verified positive per-share decimal string or null for `verified_cost`. Keep receivables and non-tradable balances separate. The following equality is exact.

```text
nav = cash + sum(position.shares * market.close)
```

A market row may include a `research` object with exactly `score` and `mean3`. Each is a number between −1 and 1 or null. Supply the independent current composite score and the mean over three consecutive research sessions including today. Missing scores exclude ordinary purchases. An unavailable mean prevents high-tier sizing. See [examples](examples/MODES.md).

Each market row includes the regular cash-market `close`, a sector ID, an `adjusted` series ordered oldest to newest with at least 252 observations, an `indicators` object and an `evidence` object. Require the latest 21 adjusted prices to be positive and complete. Earlier unknown observations use null. The affected longer features are marked missing. All prices share the same monetary unit. Use the literal sector ID `sensitive` for the group subject to the stricter cap.

| Indicator | Value |
|---|---|
| `foreign`, `trust` | Prepared cross-sectional net buying signals for the two investor categories, larger is stronger |
| `margin` | Change in margin balance over five sessions, ranked inversely |
| `growth`, `surprise`, `high` | Prepared revenue growth, surprise and high indicators. Use numeric flags for the last field. |

Supply consistent definitions across the universe. Unknown indicators use null. The importer does not derive institutional signals from transactions. Missing news alone does not set a poor-quality flag.

Each `evidence` requires a short opaque `source` ID, a verified `status` from `normal`, `attention`, `disposition`, `full_delivery`, `halt`, and reviewed booleans for `company_event`, `reversal_exit`, `poor_core_data`, `weak_fundamentals`. Set the last two from independent data-quality and fundamental checks. A failed eligibility query cannot justify a normal status. Use `eps4` for the last four reported quarterly EPS values and `yoy3` for three consecutive monthly revenue growth values. Supply numbers, or null for a missing sequence. Keep the supporting records and source times outside the repository. Never replace missing costs with the previous close.

## research-plan-v1

The saved record includes the selected mode and purchase veto, the input byte digest, policy ID, rankings, night signal, decisions, unchanged holdings, whole-lot orders, projected metrics, warnings, per-role requests and responses, and run metadata. Follow an order's `decision_ref` to the matching `decision_id`, then the `review_ref` to the manager reply. For unchanged positions use `no_trade_decisions`. Amounts and post-fee ratios are serialized as decimal strings. Empty orders are valid.

Replay expects the exact original input bytes and matching code. It checks the accepted requests and responses, recomputed decisions and metrics. It checks the shape and arithmetic of recorded usage where available. Keep a separate trusted digest to establish provenance. Local replay alone cannot authenticate a provider or prove a historical execution.
