"""Run/report completeness with fabricated rows; no experiment jobs are scored."""

import hashlib
import json
import sys

import pytest

from mmsim import experiment, run_record


def synthetic_job(job):
    p_jump, informed, seed, delays = job
    rows = []
    for delay in delays:
        for strategy in ('fixed', 'skew'):
            base = dict(p_jump=p_jump, informed=informed, seed=seed, delay=delay, strategy=strategy,
                        pnl=10, position=0, volume=20, inventory_std=1, max_abs_position=3,
                        max_drawdown=4, limited_fraction=0.25, empty_fraction=0)
            for model in ('ref', *experiment.MODELS):
                rows.append(dict(base, question='q2', model=model))
            for model in experiment.MODELS:
                rows.append(dict(base, question='q1', model=model, ref_pnl=9, ref_volume=18,
                                 false_volume=3, missed_volume=1, full_fill_mismatch=2, orders=8))
    return rows


class Pool:
    def __init__(self, workers):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def imap_unordered(self, fn, jobs):
        return map(fn, jobs)


@pytest.fixture
def artifact(tmp_path, monkeypatch):
    output = tmp_path / 'synthetic.jsonl'
    monkeypatch.setattr(sys, 'argv', ['experiment', '--seeds', '0-1', '--p-jump', '0.01',
                                     '--informed', '0', '--delays', '0', '--out', str(output)])
    monkeypatch.setattr(experiment, 'Pool', Pool)
    monkeypatch.setattr(experiment, '_job', synthetic_job)
    monkeypatch.setattr(experiment, 'run_seed', lambda *a, **k: pytest.fail('no evaluation allowed'))
    return output


def records(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def rewrite(path, rows):
    """Refresh checksum to test coverage independently of byte-change detection."""
    lines = [run_record.encode(row) for row in rows]
    digest = hashlib.sha256(''.join(lines).encode()).hexdigest()
    path.write_text(''.join(lines) + run_record.encode(dict(
        question='completion', schema=run_record.SCHEMA, rows=len(rows) - 1, sha256=digest)))


def test_runner_declares_sources_grid_and_complete_row_digest(artifact):
    experiment.main()
    declared, rows = run_record.completed_rows(artifact.read_text().splitlines(keepends=True))
    assert declared['seeds'] == [0, 1] and declared['delays'] == [0]
    assert declared['steps'] == experiment.STEPS and declared['warmup'] == experiment.WARMUP
    assert declared['strategies'] == ['fixed', 'skew']
    assert 'experiment.py' in declared['source_sha256'] and 'run_record.py' in declared['source_sha256']
    assert all(len(value) == 64 for value in declared['source_sha256'].values())
    assert len(rows) == 36


@pytest.mark.parametrize('mutation', ['missing_q1', 'missing_model', 'duplicate_q1',
                                    'undeclared_seed', 'undeclared_delay', 'undeclared_model'])
def test_grid_defects_are_rejected_even_with_matching_checksum(artifact, mutation):
    experiment.main()
    data = records(artifact)[:-1]
    if mutation == 'missing_q1':
        index = next(i for i, r in enumerate(data) if r['question'] == 'q1')
        data.pop(index)
    elif mutation == 'missing_model':
        data = [r for r in data if r.get('model') != 'queue']
    elif mutation == 'duplicate_q1':
        data.append(next(r for r in data if r['question'] == 'q1'))
    elif mutation == 'undeclared_seed':
        data[1]['seed'] = 99
    elif mutation == 'undeclared_delay':
        data[1]['delay'] = 5
    else:
        data[1]['model'] = 'undeclared'
    rewrite(artifact, data)
    with pytest.raises(ValueError):
        run_record.completed_rows(artifact.read_text().splitlines(keepends=True))


def test_missing_completion_and_modified_bytes_are_rejected(artifact):
    experiment.main()
    lines = artifact.read_text().splitlines(keepends=True)
    with pytest.raises(ValueError, match='completion'):
        run_record.completed_rows(lines[:-1])
    lines[1] = lines[1].replace('"pnl": 10', '"pnl": 11')
    with pytest.raises(ValueError, match='differs'):
        run_record.completed_rows(lines)


def test_failed_seed_is_recorded_and_excluded_without_hiding_other_seeds(artifact, monkeypatch):
    from mmsim import report
    def job(args):
        if args[2] == 1:
            return [dict(question='failure', p_jump=args[0], informed=args[1], seed=1,
                         error='synthetic failure')]
        return synthetic_job(args)
    monkeypatch.setattr(experiment, '_job', job)
    experiment.main()
    kept, failed = report.load(str(artifact))
    assert len(kept) == 18 and {row['seed'] for row in kept} == {0}
    assert failed[(0.01, 0.0)] == {1}


@pytest.mark.parametrize('mutation', ['duplicate', 'mixed'])
def test_failure_cannot_cover_duplicate_or_partially_successful_job(artifact, mutation):
    experiment.main()
    data = records(artifact)[:-1]
    failure = dict(question='failure', p_jump=0.01, informed=0.0, seed=1, error='synthetic')
    if mutation == 'duplicate':
        data = [r for r in data if r.get('seed') != 1] + [failure, failure]
    else:
        data.append(failure)
    rewrite(artifact, data)
    with pytest.raises(ValueError):
        run_record.completed_rows(artifact.read_text().splitlines(keepends=True))


def test_incomplete_worker_output_leaves_no_completion_marker(artifact, monkeypatch):
    monkeypatch.setattr(experiment, '_job', lambda job: synthetic_job(job)[:-1])
    with pytest.raises(ValueError, match='incomplete run grid'):
        experiment.main()
    assert records(artifact)[-1]['question'] != 'completion'


@pytest.mark.parametrize('arguments', [('--seeds', '2-1'), ('--delays', '0', '0'),
                                      ('--p-jump', 'nan'), ('--informed', '2')])
def test_invalid_declaration_is_refused_before_output_creation(artifact, monkeypatch, arguments):
    monkeypatch.setattr(sys, 'argv', ['experiment', '--seeds', '0', '--out', str(artifact), *arguments])
    with pytest.raises(ValueError):
        experiment.main()
    assert not artifact.exists()


def test_legacy_input_requires_explicit_exploratory_opt_in(artifact):
    from mmsim import report
    artifact.write_text(''.join(run_record.encode(row) for row in synthetic_job((0.01, 0, 0, (0,)))))
    with pytest.raises(ValueError, match='missing run manifest'):
        report.load(str(artifact))
    kept, failed = report.load(str(artifact), allow_legacy=True)
    assert len(kept) == 18 and not any(failed.values())


def test_legacy_opt_in_cannot_bypass_a_broken_v2_record(artifact):
    from mmsim import report
    experiment.main()
    artifact.write_text('\n'.join(artifact.read_text().splitlines()[:-1]) + '\n')
    with pytest.raises(ValueError, match='completion'):
        report.load(str(artifact), allow_legacy=True)


def test_report_exposes_saved_diagnostics_and_run_provenance(artifact, monkeypatch, capsys):
    from mmsim import report
    experiment.main()
    monkeypatch.setattr(sys, 'argv', ['report', str(artifact)])
    report.main()
    text = capsys.readouterr().out
    assert 'full-fill mismatches' in text and 'max absolute inventory' in text
    assert 'drawdown' in text and 'quote-limited %' in text
    assert '25.0 [25.0, 25.0]' in text
    assert 'before fees and terminal liquidation' in text
    assert 'Source bundle SHA-256:' in text and 'unfrozen-experiment-v2' in text


def test_report_refuses_different_step_normalization(artifact):
    from mmsim import report
    experiment.main()
    data = records(artifact)[:-1]
    data[0]['steps'] = 100
    rewrite(artifact, data)
    with pytest.raises(ValueError, match='normalization'):
        report.load(str(artifact))


@pytest.mark.parametrize('field,value', [('seed', False), ('delay', False), ('pnl', float('nan'))])
def test_typed_identity_and_finite_metrics_are_required(artifact, field, value):
    experiment.main()
    data = records(artifact)
    data[1][field] = value
    if field == 'pnl':
        # json.loads accepts NaN by default; the result validator must still refuse it.
        lines = [json.dumps(row) + '\n' for row in data[:-1]]
        digest = hashlib.sha256(''.join(lines).encode()).hexdigest()
        lines.append(run_record.encode(dict(question='completion', schema=run_record.SCHEMA,
                                            rows=len(data) - 2, sha256=digest)))
        artifact.write_text(''.join(lines))
    else:
        rewrite(artifact, data[:-1])
    with pytest.raises(ValueError):
        run_record.completed_rows(artifact.read_text().splitlines(keepends=True))
