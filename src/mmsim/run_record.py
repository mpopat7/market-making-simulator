"""Declared run grid and completion checks for unfrozen v2 JSONL artifacts."""

import hashlib
import json
import math
from itertools import product
from pathlib import Path
import platform
import subprocess


SCHEMA = 1


def encode(row: dict) -> str:
    return json.dumps(row, sort_keys=True, allow_nan=False) + "\n"


def manifest(*, seeds, p_jump, informed, delays, strategies, models, steps, warmup):
    package = Path(__file__).resolve().parent
    root = package.parents[1]
    try:
        commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root,
                                capture_output=True, text=True, check=True, timeout=5).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        commit = None
    record = dict(question="manifest", schema=SCHEMA, experiment="unfrozen-experiment-v2",
                  seeds=list(seeds), p_jump=list(p_jump), informed=list(informed),
                  delays=list(delays), strategies=list(strategies), models=list(models),
                  steps=steps, warmup=warmup, git_commit=commit,
                  python_version=platform.python_version(),
                  source_sha256={p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                                 for p in sorted(package.glob("*.py"))})
    record["source_bundle_sha256"] = hashlib.sha256(
        json.dumps(record["source_sha256"], sort_keys=True).encode()).hexdigest()
    expected_rows(record)
    return record


def expected_rows(record):
    if record.get("schema") != SCHEMA or record.get("experiment") != "unfrozen-experiment-v2":
        raise ValueError("unsupported run manifest")
    for axis in ("seeds", "p_jump", "informed", "delays", "strategies", "models"):
        values = record.get(axis)
        if not isinstance(values, list) or not values:
            raise ValueError(f"empty or invalid manifest axis: {axis}")
        if axis in ("strategies", "models"):
            valid = all(isinstance(v, str) and v for v in values)
        elif axis in ("seeds", "delays"):
            valid = all(type(v) is int and v >= 0 for v in values)
        else:
            valid = all(type(v) in (int, float) and math.isfinite(v) and 0 <= v <= 1 for v in values)
        if not valid or len(set(values)) != len(values):
            raise ValueError(f"invalid or duplicate manifest axis: {axis}")
    if "ref" in record["models"]:
        raise ValueError("reference must not be declared as an approximate model")
    if (type(record.get("steps")) is not int or record["steps"] <= 0
            or type(record.get("warmup")) is not int or record["warmup"] < 0):
        raise ValueError("invalid run length")
    jobs = set(product(record["p_jump"], record["informed"], record["seeds"]))
    expected = set()
    for job, delay, strategy in product(jobs, record["delays"], record["strategies"]):
        for model in record["models"]:
            expected.add((*job, "q1", delay, strategy, model))
        for model in ["ref", *record["models"]]:
            expected.add((*job, "q2", delay, strategy, model))
    return jobs, expected


def validate_rows(record, rows):
    jobs, expected = expected_rows(record)
    seen, failed = set(), set()
    for row in rows:
        if (type(row["seed"]) is not int
                or any(type(row[field]) not in (int, float) or not math.isfinite(row[field])
                       for field in ("p_jump", "informed"))
                or any(isinstance(value, float) and not math.isfinite(value) for value in row.values())):
            raise ValueError("invalid or nonfinite result values")
        job = (row["p_jump"], row["informed"], row["seed"])
        if job not in jobs:
            raise ValueError(f"undeclared scenario/seed: {job}")
        if row["question"] == "failure":
            if job in failed:
                raise ValueError(f"duplicate failure record: {job}")
            failed.add(job)
            continue
        if type(row["delay"]) is not int:
            raise ValueError("invalid result delay")
        key = (*job, row["question"], row["delay"], row["strategy"], row["model"])
        if key not in expected or key in seen:
            raise ValueError(f"undeclared or duplicate result row: {key}")
        seen.add(key)
    if any(key[:3] in failed for key in seen):
        raise ValueError("failed seed also contains result rows")
    required = {key for key in expected if key[:3] not in failed}
    if seen != required:
        raise ValueError(f"incomplete run grid: missing {len(required - seen)} result rows")


def completed_rows(lines):
    records = [json.loads(line) for line in lines]
    if len(records) < 2 or records[0].get("question") != "manifest":
        raise ValueError("missing run manifest; use --allow-legacy only for exploratory legacy reports")
    completion = records[-1]
    if completion.get("question") != "completion" or completion.get("schema") != SCHEMA:
        raise ValueError("run has no valid completion record")
    digest = hashlib.sha256("".join(lines[:-1]).encode()).hexdigest()
    rows = records[1:-1]
    if completion.get("sha256") != digest or completion.get("rows") != len(rows):
        raise ValueError("run content differs from its completion record")
    validate_rows(records[0], rows)
    return records[0], rows
