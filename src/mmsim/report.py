"""Summarize experiment rows into the tables in docs/EXPERIMENT.md, section 7.

    python3 -m mmsim.report artifacts/dev.jsonl > artifacts/dev-report.md

Every interval is a 95% percentile bootstrap over per-seed values (paired
differences where the statistic is a difference). Seeds with any failure in a
scenario are excluded from that scenario and listed.
"""

import argparse
import json
from collections import defaultdict

import numpy as np

from .run_record import completed_rows
from .world import STEPS

FEES = (0.0, 0.1)
LIQUIDATION_COST = 2
EMPTY_LIMIT = 0.05
RESAMPLES = 10_000
BOOTSTRAP_SEED = 0
PER_1000 = 1000 / 20000


def bootstrap(values: list[float]) -> tuple[float, float, float]:
    data = np.asarray(values, dtype=float)
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    means = data[rng.integers(0, len(data), (RESAMPLES, len(data)))].mean(axis=1)
    low, high = np.percentile(means, [2.5, 97.5])
    return data.mean(), low, high


def fmt(stat: tuple[float, float, float], digits: int = 1) -> str:
    mean, low, high = stat
    return f"{mean:.{digits}f} [{low:.{digits}f}, {high:.{digits}f}]"


def net_pnl(pnl: float, volume: int, position: int, fee: float) -> float:
    """Profit after fees and liquidating the final inventory."""
    return pnl - fee * volume - LIQUIDATION_COST * abs(position)


def load(path: str, *, allow_legacy=False, include_manifest=False):
    with open(path) as handle:
        lines = handle.readlines()
    first = json.loads(lines[0]) if lines else {}
    declared = None
    if first.get("question") == "manifest" or not allow_legacy:
        declared, rows = completed_rows(lines)
        if declared["steps"] != STEPS:
            raise ValueError("report step normalization differs from the declared run length")
    else:
        rows = [json.loads(line) for line in lines]
    failed = defaultdict(set)
    for row in rows:
        scenario = (row["p_jump"], row["informed"])
        if row["question"] == "failure" or row.get("empty_fraction", 0) > EMPTY_LIMIT:
            failed[scenario].add(row["seed"])
    kept = [r for r in rows if r["question"] != "failure"
            and r["seed"] not in failed[(r["p_jump"], r["informed"])]]
    return (kept, failed, declared) if include_manifest else (kept, failed)


def q1_table(rows, fee: float) -> list[str]:
    groups = defaultdict(list)
    for r in rows:
        if r["question"] == "q1":
            groups[r["p_jump"], r["informed"], r["delay"], r["strategy"], r["model"]].append(r)
    lines = [
        f"### Q1: execution error on the fixed instruction log (fee {fee})",
        "",
        "PnL error is model minus reference, mark-to-fair after fees, per 1,000 steps. "
        "Volumes are summed per run.",
        "",
        "| p_jump | informed | delay | strategy | model | PnL error | false volume | missed volume | full-fill mismatches | net volume error % | n |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for key in sorted(groups):
        g = groups[key]
        pnl_error = [((r["pnl"] - fee * r["volume"]) - (r["ref_pnl"] - fee * r["ref_volume"])) * PER_1000 for r in g]
        net = [100 * (r["volume"] - r["ref_volume"]) / max(r["ref_volume"], 1) for r in g]
        lines.append(
            "| " + " | ".join(str(k) for k in key) + " | "
            + " | ".join([fmt(bootstrap(pnl_error)),
                          fmt(bootstrap([r["false_volume"] for r in g]), 0),
                          fmt(bootstrap([r["missed_volume"] for r in g]), 0),
                          fmt(bootstrap([r["full_fill_mismatch"] for r in g]), 0),
                          fmt(bootstrap(net)), str(len(g))]) + " |"
        )
    return lines


def q2_table(rows, fee: float) -> list[str]:
    by_seed = defaultdict(dict)
    for r in rows:
        if r["question"] == "q2":
            key = (r["p_jump"], r["informed"], r["delay"], r["model"])
            sample = (r["seed"], r["strategy"])
            if sample in by_seed[key]:
                raise ValueError(f"duplicate Q2 row for {key}, {sample}")
            by_seed[key][sample] = r

    cohorts = {}
    for key, runs in by_seed.items():
        seeds = {seed for seed, _ in runs}
        expected = {(seed, strategy) for seed in seeds for strategy in ("fixed", "skew")}
        if set(runs) != expected:
            raise ValueError(f"incomplete strategy pairs for Q2 group {key}")
        cohorts[key] = sorted(seeds)
    for key, seeds in cohorts.items():
        reference = (*key[:3], "ref")
        if reference not in cohorts:
            raise ValueError(f"missing reference for Q2 group {key}")
        if seeds != cohorts[reference]:
            raise ValueError(f"different seed cohorts for Q2 group {key} and reference")

    lines = [
        f"### Q2: skew minus fixed, each strategy adapting to its own fills (fee {fee})",
        "",
        "Differences are paired by seed. PnL is after fees and liquidation, per 1,000 steps. "
        "Verdict compares the model's sign with the reference's.",
        "",
        "| p_jump | informed | delay | model | PnL difference | inventory std difference | volume difference | verdict | n |",
        "|---|---|---|---|---|---|---|---|---|",
    ]

    def stats(key):
        runs = by_seed[key]
        seeds = cohorts[key]
        diff = lambda f: [f(runs[s, "skew"]) - f(runs[s, "fixed"]) for s in seeds]
        pnl = bootstrap(diff(lambda r: net_pnl(r["pnl"], r["volume"], r["position"], fee) * PER_1000))
        return pnl, bootstrap(diff(lambda r: r["inventory_std"])), bootstrap(diff(lambda r: r["volume"])), len(seeds)

    def sign(stat):
        _, low, high = stat
        return 1 if low > 0 else -1 if high < 0 else 0

    for key in sorted(by_seed):
        pnl, inv, vol, n = stats(key)
        ref_sign = sign(stats((*key[:3], "ref"))[0])
        if key[3] == "ref":
            verdict = "reference"
        elif sign(pnl) == 0 or ref_sign == 0:
            verdict = "inconclusive"
        else:
            verdict = "agrees" if sign(pnl) == ref_sign else "disagrees"
        lines.append("| " + " | ".join(str(k) for k in key) + " | "
                     + " | ".join([fmt(pnl), fmt(inv, 2), fmt(vol, 0), verdict, str(n)]) + " |")
    return lines


def risk_table(rows) -> list[str]:
    groups = defaultdict(list)
    for row in rows:
        if row["question"] == "q2":
            groups[row["p_jump"], row["informed"], row["delay"], row["strategy"], row["model"]].append(row)
    lines = ["### Q2: inventory, drawdown and trading activity", "",
             "Drawdown uses mark-to-fair equity before fees and terminal liquidation. "
             "Quote-limited time is a percentage of run steps. Intervals are across seeds.", "",
             "| p_jump | informed | delay | strategy | model | inventory std | max absolute inventory | drawdown | quote-limited % | volume | n |",
             "|---|---|---|---|---|---|---|---|---|---|---|",
             ]
    for key in sorted(groups):
        group = groups[key]
        stats = [fmt(bootstrap([r[field] * scale for r in group])) for field, scale in (
            ("inventory_std", 1), ("max_abs_position", 1), ("max_drawdown", 1),
            ("limited_fraction", 100), ("volume", 1))]
        lines.append("| " + " | ".join(map(str, key)) + " | "
                     + " | ".join([*stats, str(len(group))]) + " |")
    return lines


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("rows")
    parser.add_argument("--allow-legacy", action="store_true",
                        help="exploratory report without declared-grid/completion evidence")
    args = parser.parse_args()
    rows, failed, declared = load(args.rows, allow_legacy=args.allow_legacy, include_manifest=True)

    out = [f"# Results from {args.rows}", ""]
    if declared:
        out += [f"Run: {declared['experiment']}; {len(declared['seeds'])} declared seeds "
                "(exact list in the artifact header).",
                f"p_jump {declared['p_jump']}; informed {declared['informed']}; "
                f"delays {declared['delays']}; steps {declared['steps']}; warmup {declared['warmup']}.",
                f"Git commit: {declared['git_commit'] or 'unavailable'}. "
                f"Source bundle SHA-256: {declared['source_bundle_sha256']}. "
                f"Python: {declared['python_version']}.", ""]
    else:
        out += ["Legacy compatibility requested: undeclared inputs have no grid or completion guarantee.", ""]
    for fee in FEES:
        out += q1_table(rows, fee) + [""] + q2_table(rows, fee) + [""]
    out += risk_table(rows) + [""]
    out.append("### Failed or excluded seeds")
    out.append("")
    if not any(failed.values()):
        out.append("None.")
    for (p_jump, informed), seeds in sorted(failed.items()):
        if seeds:
            out.append(f"- p_jump {p_jump}, informed {informed}: {sorted(seeds)}")
    print("\n".join(out))


if __name__ == "__main__":
    main()
