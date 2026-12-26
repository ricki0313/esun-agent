# Architecture and decision authority

```mermaid
flowchart TD
    A[Snapshot and evidence] --> I[Validate NAV and data]
    I --> S[Factors and cross-sectional ranks]
    S --> P[Feasible exits and whole-lot preflight]
    P --> B[Bull]
    B --> D[Bear]
    D --> M[Research Manager]
    M --> T[Deterministic Trader]
    T --> R[Risk]
    R --> F[Fund Manager]
    F --> V[Recompute allocation and limits]
    V --> J[Research plan on disk]
    J --> C[Offline replay and comparison]
    V -->|Conflict| X[Stop for review]
```

### Processing a user snapshot

| Module in `quant_agent` | Contract |
|---|---|
| `importer`, `config`, `profile.json` | Validate a single input version and policy. A user-selected core ID replaces the demo ID. |
| `features`, `selection` | Use adjusted history for features, stable tie handling and the full cross section. Report missing inputs. |
| `planning.evaluate`, `portfolio.deferrals` | Separate sale authority from the portfolio floor. Require an explicit priority only when the choice matters. |
| `planning.plan_batch`, `llm` | Build allowed options before each review, bind each answer to its evidence digest and stop on missing, duplicate, unknown or mismatched rows. |
| `execution`, `lots`, `costs` | Encode already-determined lot counts and compare exact rational, decimal and binary calculations. The unit is 1,000 shares. |
| `risk`, `active_share`, `performance` | Check exposures and friction on the resulting positive positions. Compute projected metrics separately from settled returns. |
| `verification`, `planning.verify_saved` | Rebuild the plan with recorded replies and verify the serialized business result and input checksum. |

Bull inspects supporting evidence, Bear checks downside and Research Manager reconciles the first two reviews. The deterministic Trader recomputes the proposal. Risk sees the resulting holdings and limits. Fund Manager receives the Risk decision. The allocation is recomputed after each of these last two reviews. Earlier reviews cover the top 35, core and existing positions. Risk and Fund Manager cover all existing holdings, proposed exits and original purchase candidates, including subsequent vetoes.

Reviewers accept a permitted action or request a manual check. A pending normal-mode purchase may also be declined. An `existing` choice preserves the validated proposal. It cannot turn a blocked trade into a valid one. The synthetic rotation exercise adds choices for entry, veto and sizing. Neither path asks a model to invent prices, holdings or rules. Review references check consistency with submitted data. They cannot establish whether a source was truthful.

### Choose a trading policy

The trade policy in `mode` is separate from the offline or external review transport in `run.mode`. A normal policy permits purchases, subject to gates. The final policy prohibits every increase in a position. Both preserve independent sell authority. No policy creates a sale for the purpose of raising cash or reducing exposure by itself.

In normal mode, ordinary purchases require a prepared score, verified eligibility, complete fundamental exception inputs and no heat or event block. The highest six complete three-session mean scores in the Top 15 qualify mature holdings for a 6% tier after three completed sessions. The other primary tier is 3.5%. Only new positions filling a remaining gap to 21 may use the 2.5% reserve tier from ranks 16–35. The independent core can receive a top-up towards 19% when allowed. Existing additions must clear a one-percentage-point band. A restricted core stays at its actual size inside 14–24%, with no purchases below the band. The core cap repair remains independent of that band.

The engine tests whole lots against a 3% post-cost purchase reserve, the relevant caps for every holding and sector, and a 37% sector stop on new ordinary entries. It starts with the independent core, then considers entries before additions. New positions use primary before reserve and descending research score within each group. Ties use the symbol. A veto freezes the rejected purchase and caps all remaining purchases at the quantities already reviewed. The next stage receives the updated book. If Plan B restores a position, the budget is recomputed without proceeds from the deferred sale. Every stage rechecks count, cash, exposure and tracking constraints. Unresolvable conflicts stop the plan.

A night veto blocks entries and additions. Unknown night data blocks core purchases, caps new ordinary positions at 2.5% and preserves the independent checks on existing ordinary additions. The signal cannot release a final-mode purchase ban.

### Strategy boundaries

Trend weighs 60%, ownership and margin signals 40%, and revenue ranks carry zero selection weight in this profile. Missing factors score 50. Momentum skips the most recent five sessions. The 20-session volatility and distance above the 20-session average are ranked independently. A percentile above 95 marks high volatility or heat. Heat alone never authorizes a sale. The night signal uses a strict drop below minus 1.5 sample standard deviations of 20 previous returns and a negative sector index or ADR. It cannot override an independent buy block.

| Decision | Handling |
|---|---|
| Mature ordinary exit | Rank above 35 and age at least 5. Plan B keeps whole positions when necessary to maintain 20. |
| Fundamental exception | A negative sum of four quarterly EPS observations and three consecutive negative monthly revenue growth rates. |
| Early stop | Verified return below minus twice daily volatility times the square root of completed sessions, rank above 35 and age 1–4. Unavailable cost stays unknown. |
| Restricted trading | Disposition, full delivery or a halt stops planning for eligibility and quantity checks. Attention by itself grants no sale. |
| Major issuer event or reversal exit | Either flag requires review of independent evidence and the applicable action. No automatic size is inferred. |
| Official compliance | Unsupported exposure or mandatory exit conflicts stop planning. A core excess uses the independently authorized minimum repair. |

The six exception checks are distinct from ordinary ranks. A core-specific event requires review. Internal caps are 9% for ordinary names, 3.5% for high volatility and an independent 3% for flagged weak fundamentals or poor core data. Sectors exclude the core and use 40% or 35% for `sensitive`. The active profile requires 20–23 holdings inside the outer 20–30 limit. Cash must be between zero and 25%, with a warning at 22%. Official outer limits of 10% per ordinary name and 25% for the core remain separate. Top-15 Active Share must reach 15% against each of 30 baskets, without rescaling their weights.

Quantities determine orders. The indicative fee is 0.1425% per side and sale tax is 0.3%. Fees reduce projected NAV. Decision weights use starting tradable NAV. Projected weights use projected NAV. The minimum core trim uses a whole-lot search and checks the adjacent larger position. A frozen or hypothetical earlier cash adjustment cannot create a new sale.

### Scope

This portable decision layer starts from prepared inputs. It excludes private market collectors, competition submissions, past policy calendars and historical replies. `data`, `pipeline` and `rotation` provide artificial exercises. `src/` supplies source-only compatibility checks. The installed package has no import dependency on it. Live model behaviour, data licensing, trading permissions, fill prices, corporate actions and post-trade settlement remain the operator's responsibility.
