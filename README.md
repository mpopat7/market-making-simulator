# Market making simulator

An order-book simulator for studying how execution assumptions affect market-making backtests.

A backtest can look profitable because it assumes an order fills whenever the market touches its price. In an actual order queue, other orders may trade first, only part of the order may execute, or the quote may arrive too late. This project measures how those differences affect strategy comparisons.

## Research question

How much do simplified execution assumptions change the apparent performance of a market-making strategy, and under which simulated market conditions do they change the strategy ranking?

The first version compares fixed quotes with inventory-adjusted quotes in a controlled synthetic market. A matching engine with explicit order queues provides the reference executions within that market. Simpler fill rules provide the comparisons.

## Status

Final evaluation complete, November 22, 2026, under the frozen specification `experiment-v1`. See [docs/RESULTS.md](docs/RESULTS.md).

The working tree includes later checker, result-safety and reporting maintenance for an unfrozen `experiment-v2`; see [docs/MAINTENANCE.md](docs/MAINTENANCE.md). The published v1 results describe the frozen v1 code, and no v2 evaluation has been run.

**Headline (synthetic market only):** a touch-fill backtest roughly doubles the market maker's volume and profit. A queue-position estimate comes within 3–13% on volume but always overstates it, and most of its remaining error is market impact that no replay of market-maker-free data can show. Despite these errors, no fill model reversed the ranking of inventory-skewed versus fixed quotes in any of the 54 final settings.

```bash
python3 -m venv .venv && .venv/bin/pip install -e '.[test]'
.venv/bin/python3 -m pytest

# development run and report (about 90 seconds on 14 cores)
.venv/bin/pip install -e '.[report]'
.venv/bin/python3 -m mmsim.experiment --seeds 0-99 --out artifacts/dev.jsonl
.venv/bin/python3 -m mmsim.report artifacts/dev.jsonl > artifacts/dev-report.md
```

## First version

- One instrument and a Python matching engine with price/time priority.
- Market and limit orders, cancellations, partial fills, and deterministic event replay.
- Fixed quotes and inventory-adjusted quotes under a documented order-flow model.
- Comparisons of reference executions with simplified fill assumptions, including fees and, after the baseline works, explicit delays.
- A reproducible report covering execution errors, profit after costs, inventory exposure, uncertainty, and strategy rankings.

The first milestone is a six-event example that checks matching and accounting. The [project plan](docs/PLAN.md) specifies its expected outcomes and the experiment milestones.

## Run records and reports

New JSONL artifacts begin with a v2 manifest declaring the exact seeds, scenario axes,
strategies, execution models, step counts and source hashes. A final completion record
binds that header and the result rows with a SHA-256 digest. The runner writes it only
after checking the full declared grid, including explicit whole-seed failures. A crash or
incomplete worker output leaves an artifact that reporting refuses as incomplete. Existing
output paths remain protected by exclusive creation.

The report checks the declaration, digest, row uniqueness, complete Q1/Q2 coverage and
step normalization before aggregating. It prints the declared configuration and source
identity. Q1 includes saved full-fill mismatch counts; a separate Q2 table shows inventory
spread, maximum absolute inventory, mark-to-fair drawdown before fees/liquidation,
quote-limited time and volume. Intervals remain per-seed percentile bootstraps.

Old files require explicit `--allow-legacy` exploratory reporting, which prints a coverage
warning. That option cannot bypass a broken v2 completion record. These are consistency
checks, not authentication or a guarantee that the simulated model is scientifically valid.
The source fingerprint is a startup snapshot; concurrent source changes and power-loss
durability remain outside the evidence. No historical artifacts were regenerated.

## Interpretation

The reference engine defines correct executions under the synthetic market's stated rules. It does not establish how hypothetical orders would have traded in a real market. Recorded exchange data is a later extension, subject to the information available about queues, delays, and market impact.

Inventory-aware quoting and queue models already have a substantial literature. The intended contribution is a tested implementation and a measured comparison with reproducible assumptions. See the [references and design decisions](docs/DESIGN.md).

## Continue development

Read [AGENTS.md](AGENTS.md) and [docs/MAINTENANCE.md](docs/MAINTENANCE.md) for the current work. The milestones in [docs/PLAN.md](docs/PLAN.md) are complete; preserve the v1 specification/results and define any new evaluation before running it. The simulator has no runtime dependencies. Tests use pytest and the report uses numpy.
