"""Output preservation and input-cohort checks for result reporting."""

import sys

import pytest

from mmsim import experiment


def test_existing_output_is_preserved_before_workers_start(tmp_path, monkeypatch):
    output = tmp_path / "existing.jsonl"
    output.write_text("existing synthetic results\n")
    monkeypatch.setattr(sys, "argv", ["experiment", "--seeds", "0", "--out", str(output)])
    def no_workers(*args):
        pytest.fail("workers started before checking the output path")
    monkeypatch.setattr(experiment, "Pool", no_workers)
    with pytest.raises(FileExistsError):
        experiment.main()
    assert output.read_text() == "existing synthetic results\n"


def q2_row(seed, strategy, model, pnl):
    return dict(question="q2", p_jump=0.01, informed=0.0, delay=0, seed=seed,
                strategy=strategy, model=model, pnl=pnl, position=0, volume=0, inventory_std=0)


def rows_for(models=("ref", "queue"), seeds=(0, 1)):
    return [q2_row(seed, strategy, model, 1 if strategy == "skew" else 0)
            for model in models for seed in seeds for strategy in ("fixed", "skew")]


def test_complete_matching_cohorts_keep_the_agreement():
    pytest.importorskip("numpy")
    from mmsim import report
    lines = report.q2_table(rows_for(), 0.0)
    queue = next(line for line in lines if line.startswith("| 0.01 | 0.0 | 0 | queue |"))
    assert "| agrees |" in queue


@pytest.mark.parametrize("case, message", [
    ("different_seeds", "different seed cohorts"),
    ("missing_strategy", "incomplete strategy pairs"),
    ("missing_reference", "missing reference"),
    ("duplicate_row", "duplicate Q2 row"),
])
def test_invalid_comparison_inputs_fail_closed(case, message):
    pytest.importorskip("numpy")
    from mmsim import report
    rows = rows_for()
    if case == "different_seeds":
        rows = [r for r in rows if not (r["model"] == "queue" and r["seed"] == 1)]
    elif case == "missing_strategy":
        rows = rows[:-1]
    elif case == "missing_reference":
        rows = [r for r in rows if r["model"] != "ref"]
    else:
        rows.append(dict(rows[0]))
    with pytest.raises(ValueError, match=message):
        report.q2_table(rows, 0.0)
