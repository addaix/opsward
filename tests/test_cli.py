"""Tests for opsward.cli output."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / 'fixtures'


def _run_cli(*args, expect_rc=None):
    """Run opsward CLI and return (stdout, stderr, returncode)."""
    result = subprocess.run(
        [sys.executable, '-m', 'opsward', *args],
        capture_output=True,
        text=True,
        cwd=str(Path(__file__).parent.parent),
    )
    if expect_rc is not None:
        assert result.returncode == expect_rc, (
            f'Expected rc={expect_rc}, got {result.returncode}\n'
            f'stderr: {result.stderr}'
        )
    return result.stdout, result.stderr, result.returncode


# -- Text output --


def test_text_output_contains_report():
    stdout, _, _ = _run_cli('diagnose', str(FIXTURES / 'python_project'))
    assert 'Diagnosis Report' in stdout
    assert 'CLAUDE.md quality' in stdout
    assert 'Grade:' in stdout


def test_text_output_bare_project():
    stdout, _, rc = _run_cli('diagnose', str(FIXTURES / 'bare_project'))
    assert 'Grade: F' in stdout
    assert rc == 1  # issues found


# -- JSON output --


def test_json_output_valid():
    stdout, _, _ = _run_cli(
        'diagnose', str(FIXTURES / 'python_project'), '--format', 'json'
    )
    data = json.loads(stdout)
    assert 'overall_score' in data
    assert 'grade' in data
    assert 'scores' in data
    assert isinstance(data['scores'], list)


def test_json_output_has_all_fields():
    stdout, _, _ = _run_cli(
        'diagnose', str(FIXTURES / 'python_project'), '--format', 'json'
    )
    data = json.loads(stdout)
    assert data['project_type'] == 'python'
    score_names = {s['name'] for s in data['scores']}
    assert 'CLAUDE.md quality' in score_names


# -- Error handling --


def test_nonexistent_path():
    _, stderr, rc = _run_cli('diagnose', '/nonexistent/path/12345')
    assert rc == 2
    assert 'not a directory' in stderr.lower() or 'error' in stderr.lower()


# -- eval (report-only; only the free rubric judge is exercised) --


def test_eval_finds_golden_tasks_in_the_docs_folder(tmp_path):
    (tmp_path / 'pyproject.toml').write_text('')
    (tmp_path / 'CLAUDE.md').write_text('# P\n\nAlways run `pytest -x`.\n')
    tasks_file = tmp_path / 'misc' / 'docs' / 'evals' / 'golden_tasks.json'
    tasks_file.parent.mkdir(parents=True)
    tasks_file.write_text(
        json.dumps([{'name': 't', 'prompt': 'Test it.', 'expect': ['pytest -x']}])
    )
    stdout, _, _ = _run_cli('eval', str(tmp_path), '-f', 'json', expect_rc=0)
    out = json.loads(stdout)
    assert out['judge']['judge'] == 'rubric'
    assert out['golden']['delta'] == 1.0


def _primitive_project(tmp_path, skill_text, *, twin=False):
    (tmp_path / 'pyproject.toml').write_text('')
    (tmp_path / 'CLAUDE.md').write_text('# P\n\nAlways run `pytest -x`.\n')
    skill = tmp_path / '.claude' / 'skills' / 'py-env'
    skill.mkdir(parents=True)
    (skill / 'SKILL.md').write_text(
        f'---\nname: py-env\ndescription: Python env.\n---\n\n{skill_text}\n'
    )
    if twin:
        agents = tmp_path / '.claude' / 'agents'
        agents.mkdir(parents=True)
        (agents / 'py-env.md').write_text('---\nname: py-env\ndescription: Twin.\n---\nuse uv\n')
    tasks_file = tmp_path / 'misc' / 'docs' / 'evals' / 'golden_tasks.json'
    tasks_file.parent.mkdir(parents=True)
    tasks_file.write_text(
        json.dumps([{'name': 'env', 'prompt': 'Set up the env.', 'expect': ['use uv']}])
    )


def test_eval_primitive_reports_with_without_delta_and_no_flag(tmp_path):
    _primitive_project(tmp_path, 'Always use uv: use uv.')
    stdout, _, _ = _run_cli(
        'eval', str(tmp_path), '--primitive', 'py-env', '-f', 'json', expect_rc=0
    )
    out = json.loads(stdout)
    assert out['judge'] is None  # the CLAUDE.md judge is skipped for a primitive
    g = out['golden']
    assert g['primitive'] == {'kind': 'skill', 'name': 'py-env'}
    assert (g['with'], g['without'], g['delta'], g['regressed']) == (1.0, 0.0, 1.0, False)
    assert g['verdict'] == 'ok' and g['completed'] == {'with': 1, 'without': 1}


def test_eval_primitive_flags_a_delta_below_the_bound_and_still_exits_0(tmp_path):
    _primitive_project(tmp_path, 'Always use pip.')
    stdout, _, _ = _run_cli(
        'eval', str(tmp_path), '--primitive', 'py-env', '--min-delta', '0.5', expect_rc=0
    )
    assert 'FLAG: delta +0% is below the bound +50% (1 runs with, 1 without)' in stdout
    assert 'pass rate 0% with the primitive' in stdout
    assert 'Judge' not in stdout


def test_eval_primitive_names_must_be_unambiguous_and_known(tmp_path):
    _primitive_project(tmp_path, 'use uv', twin=True)
    _, err, _ = _run_cli('eval', str(tmp_path), '--primitive', 'py-env', expect_rc=2)
    assert 'both a skill and an agent' in err
    stdout, _, _ = _run_cli(
        'eval', str(tmp_path), '--primitive', 'agent:py-env', '-f', 'json', expect_rc=0
    )
    assert json.loads(stdout)['golden']['primitive']['kind'] == 'agent'
    _, err, _ = _run_cli('eval', str(tmp_path), '--primitive', 'nope', expect_rc=2)
    assert "no skill or agent named 'nope'" in err
    _, err, _ = _run_cli('eval', str(tmp_path), '--min-delta', '2', expect_rc=2)
    assert 'min-delta' in err
    _, err, _ = _run_cli('eval', str(tmp_path), '--min-delta', '0.5', expect_rc=2)
    assert '--min-delta needs --primitive' in err


def test_eval_primitive_needs_tasks_and_readable_text(tmp_path):
    _primitive_project(tmp_path, '   ')  # a skill with no body: both arms would be the same
    (tmp_path / '.claude' / 'skills' / 'py-env' / 'SKILL.md').write_text('')
    _, err, _ = _run_cli('eval', str(tmp_path), '--primitive', 'py-env', expect_rc=2)
    assert 'no readable text' in err
    bare = tmp_path / 'b'
    bare.mkdir()
    (bare / 'pyproject.toml').write_text('')
    _, err, _ = _run_cli('eval', str(bare), '--primitive', 'x', expect_rc=2)
    assert 'no skill or agent' in err or 'needs golden tasks' in err


def test_eval_without_claude_md_or_tasks_still_exits_0():
    stdout, _, _ = _run_cli(
        'eval', str(FIXTURES / 'bare_project'), '-f', 'json', expect_rc=0
    )
    assert json.loads(stdout) == {
        'project': 'bare_project',
        'judge': None,
        'golden': None,
    }


@pytest.mark.parametrize(
    'args, message',
    [
        (['--judge', 'nope'], 'judge must be'),
        (['--samples', '0'], 'at least 1'),
        (['--tasks', 'no/such/tasks.json'], 'is not a file'),
    ],
)
def test_eval_usage_errors_exit_2(args, message):
    _, stderr, _ = _run_cli(
        'eval', str(FIXTURES / 'python_project'), *args, expect_rc=2
    )
    assert message in stderr


def test_eval_reports_a_malformed_tasks_file(tmp_path):
    bad = tmp_path / 'tasks.json'
    bad.write_text('{"not": "a list"}')
    _, stderr, _ = _run_cli(
        'eval', str(FIXTURES / 'python_project'), '--tasks', str(bad), expect_rc=2
    )
    assert 'cannot read the golden tasks' in stderr


def test_eval_reports_duplicate_task_names(tmp_path):
    dupes = tmp_path / 'tasks.json'
    dupes.write_text(json.dumps([{'name': 'a', 'prompt': 'x'}] * 2))
    _, stderr, _ = _run_cli(
        'eval', str(FIXTURES / 'python_project'), '--tasks', str(dupes), expect_rc=2
    )
    assert 'must be unique' in stderr


def test_eval_exam_line_appends_one_exam_line_per_run(tmp_path):
    project = tmp_path / 'p'
    project.mkdir()
    _primitive_project(project, 'Always use uv: use uv.')
    out = tmp_path / 'exams.jsonl'
    for runs in ('1', '2'):
        _run_cli('eval', str(project), '--primitive', 'py-env', '--runs', runs,
                 '--exam-line', str(out), expect_rc=0)
    one, two = [json.loads(l) for l in out.read_text().splitlines()]
    assert one['subject'] == '.claude/skills/py-env/SKILL.md' and one['kind'] == 'value-added'
    assert one['exam'] == 'misc/docs/evals/golden_tasks.json'
    assert (one['pass'], one['total'], one['cases'], one['trials']) == (1, 1, 1, 1)
    assert one['baseline'] == {'pass': 0, 'total': 1, 'arm': 'without'}
    assert one['model'] == 'none:echo-agent' and one['graders'] == ['program']
    assert one['status'] == 'run' and one['cost'] == {'agent_calls': 2}
    assert 'subject_version' not in one and 'subject_commit' not in one  # no git, no roster
    assert (two['rate'], two['baseline'], two['trials']) == (1.0, {'rate': 0.0, 'arm': 'without'}, 2)
    assert 'pass' not in two


def test_eval_exam_line_names_a_rostered_primitive_and_a_dirty_checkout(tmp_path):
    project = tmp_path / 'p'
    project.mkdir()
    _primitive_project(project, 'Always use uv: use uv.')
    skill = project / '.claude' / 'skills' / 'py-env' / 'SKILL.md'
    skill.write_text(skill.read_text().replace(
        'description: Python env.\n',
        'description: Python env.\nmetadata:\n  equerry: "{team: dev, class: mechanic, '
        'origin: human, version: 3, status: active}"\n'))
    git = ['git', '-C', str(project), '-c', 'user.name=t', '-c', 'user.email=t@t']
    subprocess.run([*git, 'init', '-q'], check=True)
    subprocess.run([*git, 'add', '-A'], check=True)
    subprocess.run([*git, 'commit', '-qm', 'x'], check=True)
    out = tmp_path / 'exams.jsonl'
    _run_cli('eval', str(project), '--primitive', 'py-env', '--exam-line', str(out), expect_rc=0)
    skill.write_text(skill.read_text() + '\nMore.\n')
    _run_cli('eval', str(project), '--primitive', 'py-env', '--exam-line', str(out), expect_rc=0)
    clean, dirty = [json.loads(l) for l in out.read_text().splitlines()]
    assert (clean['subject'], clean['subject_version'], clean['team']) == ('dev/py-env', '3', 'dev')
    assert not clean['subject_commit'].endswith('-dirty')
    assert dirty['subject_commit'] == clean['subject_commit'] + '-dirty'


def test_eval_exam_line_to_a_bad_path_keeps_the_report_and_exit_0(tmp_path):
    _primitive_project(tmp_path, 'Always use uv: use uv.')
    stdout, stderr, _ = _run_cli('eval', str(tmp_path), '--primitive', 'py-env',
                                 '--exam-line', str(tmp_path / 'no' / 'x.jsonl'), expect_rc=0)
    assert 'Primitive skill' in stdout and 'No result line: cannot write' in stderr


def test_eval_exam_line_without_golden_tasks_writes_nothing(tmp_path):
    (tmp_path / 'CLAUDE.md').write_text('# P\n')
    out = tmp_path / 'exams.jsonl'
    _, stderr, _ = _run_cli('eval', str(tmp_path), '--exam-line', str(out), expect_rc=0)
    assert not out.exists() and 'No result line' in stderr


def _git_commit_all(project):
    git = ['git', '-C', str(project), '-c', 'user.name=t', '-c', 'user.email=t@t']
    subprocess.run([*git, 'init', '-q'], check=True)
    subprocess.run([*git, 'add', '-A'], check=True)
    subprocess.run([*git, 'commit', '-qm', 'x'], check=True)


def test_eval_exam_line_matches_the_roster_by_file_not_by_name(tmp_path):
    project = tmp_path / 'p'
    project.mkdir()
    _primitive_project(project, 'Always use uv: use uv.')
    agents = project / '.claude' / 'agents'
    agents.mkdir(parents=True)
    (agents / 'a.md').write_text('---\nname: b\ndescription: A.\n---\nuse uv\n')
    (agents / 'b.md').write_text(
        '---\nname: c\ndescription: B.\nmetadata:\n  equerry: "{team: dev, class: mechanic, '
        'origin: human, version: 9, status: active}"\n---\nuse pip\n')
    out = tmp_path / 'exams.jsonl'
    _run_cli('eval', str(project), '--primitive', 'agent:b', '--exam-line', str(out), expect_rc=0)
    line = json.loads(out.read_text())
    assert line['subject'] == '.claude/agents/a.md' and 'subject_version' not in line


def test_eval_exam_line_untracked_or_outside_files_are_dirty(tmp_path):
    project = tmp_path / 'p'
    project.mkdir()
    _primitive_project(project, 'Always use uv: use uv.')
    _git_commit_all(project)
    outside = tmp_path / 'tasks.json'
    outside.write_text((project / 'misc' / 'docs' / 'evals' / 'golden_tasks.json').read_text())
    out = tmp_path / 'exams.jsonl'
    _run_cli('eval', str(project), '--primitive', 'py-env', '--tasks', str(outside),
             '--exam-line', str(out), expect_rc=0)
    line = json.loads(out.read_text())
    assert line['exam'] == 'tasks.json' and line['subject_commit'].endswith('-dirty')
    (project / 'CLAUDE.md').write_text('# P\n\nChanged.\n')
    out.unlink()
    _run_cli('eval', str(project), '--primitive', 'py-env', '--exam-line', str(out), expect_rc=0)
    assert json.loads(out.read_text())['subject_commit'].endswith('-dirty')


@pytest.mark.parametrize('layout', ['dot-claude', 'agents-import', 'agents-import-bom'])
def test_eval_exam_line_an_edited_config_the_arms_read_is_dirty(tmp_path, layout):
    project = tmp_path / 'p'
    project.mkdir()
    _primitive_project(project, 'Always use uv: use uv.')
    if layout == 'dot-claude':
        (project / 'CLAUDE.md').rename(project / '.claude' / 'CLAUDE.md')
        edited = project / '.claude' / 'CLAUDE.md'
    else:
        (project / 'AGENTS.md').write_text('# Agents\n\nRun `pytest -x`.\n')
        bom = '\ufeff' if layout.endswith('bom') else ''
        (project / 'CLAUDE.md').write_text(bom + '@AGENTS.md\n', encoding='utf-8')
        edited = project / 'AGENTS.md'
    _git_commit_all(project)
    edited.write_text(edited.read_text() + '\nChanged.\n')
    out = tmp_path / 'exams.jsonl'
    _run_cli('eval', str(project), '--primitive', 'py-env', '--exam-line', str(out), expect_rc=0)
    assert json.loads(out.read_text())['subject_commit'].endswith('-dirty')


def test_eval_exam_line_an_agents_md_no_arm_read_leaves_the_commit_clean(tmp_path):
    project = tmp_path / 'p'
    project.mkdir()
    _primitive_project(project, 'Always use uv: use uv.')
    (project / 'AGENTS.md').write_text('# Agents\n')
    _git_commit_all(project)
    (project / 'AGENTS.md').write_text('# Agents\n\nChanged.\n')
    out = tmp_path / 'exams.jsonl'
    _run_cli('eval', str(project), '--primitive', 'py-env', '--exam-line', str(out), expect_rc=0)
    assert not json.loads(out.read_text())['subject_commit'].endswith('-dirty')


def test_eval_exam_line_takes_a_team_for_what_declares_none(tmp_path):
    project = tmp_path / 'p'
    project.mkdir()
    _primitive_project(project, 'Always use uv: use uv.')
    out = tmp_path / 'exams.jsonl'
    exam = ('eval', str(project), '--exam-line', str(out), '--owner-team', 'ops')
    _run_cli(*exam, '--primitive', 'py-env', expect_rc=0)
    _run_cli(*exam, expect_rc=0)  # CLAUDE.md
    skill = project / '.claude' / 'skills' / 'py-env' / 'SKILL.md'
    skill.write_text(skill.read_text().replace(
        'description: Python env.\n',
        'description: Python env.\nmetadata:\n  equerry: "{team: dev, class: mechanic, '
        'origin: human, version: 3, status: active}"\n'))
    _run_cli(*exam, '--primitive', 'py-env', expect_rc=0)
    lines = [json.loads(l) for l in out.read_text().splitlines()]
    assert [(l['subject'], l['team']) for l in lines] == [
        ('.claude/skills/py-env/SKILL.md', 'ops'), ('CLAUDE.md', 'ops'), ('dev/py-env', 'dev')]
    _, stderr, _ = _run_cli('eval', str(project), '--owner-team', '2ops', expect_rc=2)
    assert 'a letter first' in stderr


def test_eval_exam_line_never_writes_a_dotdot_path(tmp_path):
    project = tmp_path / 'p'
    project.mkdir()
    _primitive_project(project, 'Always use uv: use uv.')
    outside = tmp_path / 'tasks.json'
    outside.write_text((project / 'misc' / 'docs' / 'evals' / 'golden_tasks.json').read_text())
    out = tmp_path / 'exams.jsonl'
    _run_cli('eval', str(project), '--primitive', 'py-env', '--tasks',
             str(project / '..' / 'tasks.json'), '--exam-line', str(out), expect_rc=0)
    assert json.loads(out.read_text())['exam'] == 'tasks.json'
