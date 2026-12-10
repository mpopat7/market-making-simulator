# Post-v1 maintenance

The original experiment specification and results remain attached to the frozen `experiment-v1` revision. Changes made afterward belong to an unfrozen `experiment-v2` working tree, following EXPERIMENT.md section 9. No v2 experiment has been frozen or evaluated, and no historical score is attributed to the newer code.

## December 4, 2026: invariant-checker repair

The checker now rejects negative remaining quantities and resting orders missing from the order registry or referring to a different registry object. The former quantity equation could not detect overfill because remaining quantity is defined from the other fields. Four corrupt-state regressions exercise the repair.

This changes diagnostic checks, not matching or fill rules. The v1 specification, historical results and evaluation outputs are preserved; no final seeds were rerun. Existing v1 scores have not been revalidated against a new evaluation.

## December 5, 2026: result-safety repair

The experiment runner now creates output files exclusively. Reusing an existing output path raises an error before workers start and preserves the existing file.

Q2 reporting rejects duplicate rows, incomplete fixed/skew pairs, missing reference groups and model/reference groups with different seed cohorts. Valid matching cohorts retain the existing calculations and verdicts. These checks do not validate a full scenario or seed manifest, or Q1 coverage.

Six synthetic regression cases cover output preservation and valid/invalid Q2 inputs; all 36 tests pass. The v1 specification and results are unchanged, and no final evaluation was rerun.

Future changes to models, metrics or scenario choices need their own written reason and a declared v2 design before evaluation. Keep new outputs separate from v1 files, preserve null results, and follow the original project privacy and commit/remote-state rules.

## December 10, 2026: forward run records and saved diagnostics

New runner artifacts declare the complete seed/scenario/delay/strategy/model grid and
record current source hashes, Git revision and Python version. They end with a content
digest and completion record only when every declared row or whole-seed failure is
accounted for. Missing Q1 rows, entirely absent models, duplicates, undeclared identities,
nonfinite values and mixed failure/result rows are refused. Report loading also rejects
missing completion, modified contents and incompatible step normalization. Legacy input
requires explicit exploratory opt-in and a visible warning.

The Q1 report now exposes saved full-fill mismatch counts. A separate Q2 table exposes
the already recorded maximum absolute inventory, drawdown, quote-limited time, inventory
spread and volume, with the existing per-seed bootstrap. Drawdown remains before fees and
terminal liquidation. No matching, fill, strategy, scenario, seed-budget or accounting rule
changed, and no new diagnostic was scored from an experiment.

All 59 tests pass: the existing 36 plus 23 artifact/report cases with fabricated worker
rows. The new tests never run simulation jobs; the existing seed-3 determinism fixtures
remain ordinary unit checks. Frozen EXPERIMENT.md and RESULTS.md hashes are unchanged.
No v2 evaluation, final-seed rerun, historical regeneration, commit or publication occurred.
This records forward consistency evidence, not recovery of unavailable v1 raw outputs or
cryptographic authentication. Concurrent source drift and power-loss durability remain limits.
