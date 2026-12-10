#!/usr/bin/env python3
"""
Benchmark: how many tokens and turns does an AI coding agent need for typical SDC tasks?
(projects/agents.plan.md, M0/M3; design in projects/agents.architecture.md, section 3)

    python scripts/agent_bench/bench.py selftest [--task ID]       # no agent, no API costs
    python scripts/agent_bench/bench.py seed --task ID              # build one project to look at
    python scripts/agent_bench/bench.py run --condition kit,mcp --runs 5 [--task ID … | --set held-out] [--model M]

Conditions: ``baseline`` (SDC project, no agent kit), ``kit`` (SDC project with the agent kit), ``free`` (the same
app in plain Django; the agent may use any framework except SDC — tasks in tasks_free.py), ``mcp`` (the baseline
project, no kit, with the SimpleDomControlMCP server ``sdc-dev`` connected over stdio; ``--mcp-checkout``).
    python scripts/agent_bench/bench.py summarize RESULTS.jsonl … [--reference kit]
    python scripts/agent_bench/bench.py analyze RESULTS.jsonl …     # runs made with --transcripts

``run`` with several conditions (``--condition kit,mcp``) runs them alternately: for every run and task each
condition once, in alternating order, so that drift over time (provider load, prices) affects all of them alike.
``summarize`` reports per condition the totals, run metrics from the transcripts and, against ``--reference``, the
differences with a bootstrap 95 % interval (runs resampled within each task), separately for the design tasks and
the held-out tasks (``Task.held_out``: not used to tune the kit or the MCP server).

Run it with the Python of the SimpleDomControl development environment (``poetry run``). ``run`` starts
``claude -p`` in temporary projects (by default with an allow-list of tools, see agent.py) and costs API usage
(``--budget`` caps each run).
"""
import argparse
import datetime
import json
import os
import statistics
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from agent import claude_version, run_claude, run_metrics, summarize_steps, total_input  # noqa: E402
from project import REPO, changed_files, create_project, env_for, project_python, remove_project  # noqa: E402
from tasks import tasks_for  # noqa: E402

RESULTS = REPO / 'projects' / 'agents-bench' / 'results'
MCP_SERVER = 'sdc-dev'
MCP_CHECKOUT = REPO.parent / 'SimpleDomControlMCP'
CONDITIONS = ['baseline', 'kit', 'free', 'mcp']


def write_mcp_config(project, checkout, timeout):
    """The ``--mcp-config`` file of a run (next to the project, so it is not one of the agent's changes)."""
    from project import python
    config = {'mcpServers': {MCP_SERVER: {
        'command': 'uv',
        'args': ['run', '--locked', '--quiet', '--project', str(checkout), 'sdc-mcp', '--project', str(project),
                 '--python', python(), '--timeout', str(timeout)]}}}
    path = Path(project).parent / 'mcp.json'
    path.write_text(json.dumps(config, indent=1))
    return path


def _mcp_version(checkout):
    """Version and commit of the SimpleDomControlMCP checkout (``+dirty`` with uncommitted changes)."""
    import re
    match = re.search(r'(?m)^version = "([^"]+)"', (Path(checkout) / 'pyproject.toml').read_text())
    commit = subprocess.run(['git', 'rev-parse', '--short', 'HEAD'], cwd=checkout, capture_output=True, text=True)
    dirty = subprocess.run(['git', 'status', '--porcelain', '--untracked-files=no'], cwd=checkout,
                           capture_output=True, text=True).stdout.strip()
    return f"{match.group(1) if match else 'unknown'}+{commit.stdout.strip() or 'nogit'}{'+dirty' if dirty else ''}"


def run_check(task, project, condition='baseline'):
    result = subprocess.run([project_python(project), str(HERE / 'run_check.py'), task.id, str(project), condition],
                            cwd=project,
                            env=env_for(project), capture_output=True, text=True, timeout=600)
    line = next((l for l in result.stdout.splitlines() if l.startswith('RESULT ')), None)
    if line is None:
        return {'passed': False, 'details': {'runner': {'ok': False, 'detail': result.stderr[-2000:]}}}
    return json.loads(line[len('RESULT '):])


TASK_SETS = ('design', 'held-out', 'all')


def _tasks(ids, condition='baseline', task_set='design'):
    """The tasks named by ``ids``, else those of ``task_set`` (design: the tasks the kit and the MCP server were
    tuned on; held-out: the others)."""
    by_id = tasks_for(condition)
    if not ids:
        return [t for t in by_id.values()
                if task_set == 'all' or getattr(t, 'held_out', False) == (task_set == 'held-out')]
    unknown = [i for i in ids if i not in by_id]
    if unknown:
        sys.exit(f"Unknown task(s): {', '.join(unknown)}. Known: {', '.join(by_id)}")
    return [by_id[i] for i in ids]


def _sdc_version():
    """The version in pyproject.toml of this checkout (the install metadata of an editable install can be stale)."""
    import re
    match = re.search(r'(?m)^version = "([^"]+)"', (REPO / 'pyproject.toml').read_text())
    commit = subprocess.run(['git', 'rev-parse', '--short', 'HEAD'], cwd=REPO, capture_output=True, text=True)
    return f"{match.group(1) if match else 'unknown'}+{commit.stdout.strip() or 'nogit'}"


def cmd_selftest(args):
    """Every check must fail on the seeded project and pass after the reference solution."""
    ok = True
    for task in _tasks(args.task, args.condition, args.set):
        project = create_project(task, condition=args.condition)
        try:
            before = run_check(task, project, args.condition)
            task.solve(project)
            after = run_check(task, project, args.condition)
        finally:
            if not args.keep:
                remove_project(project)
        good = not before['passed'] and after['passed']
        ok &= good
        print(f"{'ok  ' if good else 'FAIL'} {task.id:<16} before={before['passed']} after={after['passed']}"
              + ('' if args.keep is False else f'  {project}'))
        if not good:
            print('     before:', json.dumps(before['details'])[:600])
            print('     after: ', json.dumps(after['details'])[:600])
    return 0 if ok else 1


def cmd_seed(args):
    task = tasks_for(args.condition)[args.task] if args.task else None
    project = create_project(task, condition=args.condition)
    print(project)
    if task:
        print('\nPrompt:\n' + task.full_prompt)
    return 0


def _conditions(value):
    conditions = [c.strip() for c in value.split(',') if c.strip()]
    unknown = [c for c in conditions if c not in CONDITIONS]
    if not conditions or unknown or len(set(conditions)) != len(conditions):
        raise argparse.ArgumentTypeError(f'conditions: a comma-separated list of {", ".join(CONDITIONS)}')
    return conditions


def schedule(task_ids, conditions, runs):
    """``[(run, task id, condition)]``: per run and task every condition once, in alternating order."""
    order = []
    for run in range(1, runs + 1):
        for index, task_id in enumerate(task_ids):
            rotated = conditions if (run + index) % 2 else list(reversed(conditions))
            order += [(run, task_id, condition) for condition in rotated]
    return order


def cmd_run(args):
    conditions = args.condition
    RESULTS.mkdir(parents=True, exist_ok=True)
    name = '-'.join(conditions)
    out = (Path(args.out) if args.out else RESULTS / f'{datetime.date.today()}-{name}.jsonl').resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        present = {json.loads(line).get('condition') for line in out.read_text().splitlines() if line.strip()}
        if present - set(conditions):
            sys.exit(f'{out} already holds runs of condition(s) {", ".join(sorted(present))}; use another --out '
                     f'for condition(s) {", ".join(conditions)}')
    task_ids = [task.id for task in _tasks(args.task, conditions[0], args.set)]
    tasks = {condition: {task.id: task for task in _tasks(task_ids, condition)} for condition in conditions}
    mcp_checkout = Path(args.mcp_checkout).resolve() if 'mcp' in conditions else None
    if mcp_checkout is not None:
        if not (mcp_checkout / 'pyproject.toml').exists():
            sys.exit(f'No SimpleDomControlMCP checkout at {mcp_checkout} (--mcp-checkout)')
        subprocess.run(['uv', 'sync', '--locked', '--quiet', '--project', str(mcp_checkout)], check=True)
    cli = claude_version()
    print(f'{len(task_ids)} task(s) x {args.runs} run(s), condition(s) {", ".join(conditions)}, '
          f'model {args.model or "default"}, claude {cli} -> {out}')
    for run, task_id, condition in schedule(task_ids, conditions, args.runs):
        task = tasks[condition][task_id]
        uses_mcp = condition == 'mcp'
        project = create_project(task, condition=condition)
        try:
            mcp_config = write_mcp_config(project, mcp_checkout, args.mcp_timeout) if uses_mcp else None
            agent = run_claude(project, task.full_prompt, args.model, args.budget, timeout_s=args.timeout,
                               permissions=args.permissions, transcript=args.transcripts,
                               mcp_config=mcp_config, mcp_server=MCP_SERVER)
            status = (agent.get('mcp_servers') or {}).get(MCP_SERVER)
            if mcp_config and status not in (None, 'connected'):
                # Without the server the run would silently measure the baseline condition
                agent['error'] = f'MCP server {MCP_SERVER} not connected ({status})'
            check = run_check(task, project, condition)
            files = changed_files(project)
        finally:
            keep = args.keep or (args.keep_failed and not locals().get('check', {}).get('passed', False))
            if not keep:
                remove_project(project)
        record = {
            'task': task.id, 'held_out': task.held_out, 'condition': condition, 'run': run,
            'model': args.model or 'default',
            'models_used': sorted((agent.get('model_usage') or {}).keys()),
            'claude_version': cli, 'permissions': args.permissions,
            'sdc_version': _sdc_version(),
            **({'mcp_version': _mcp_version(mcp_checkout)} if uses_mcp else {}),
            'date': datetime.datetime.now().isoformat(timespec='seconds'),
            'passed': check['passed'], 'checks': check['details'], 'changed_files': files,
            'agent': {k: v for k, v in agent.items() if k != 'steps'}, 'total_input_tokens': total_input(agent),
        }
        if 'steps' in agent:
            record['activity'] = summarize_steps(agent['steps'])
            record['metrics'] = run_metrics(agent['steps'], MCP_SERVER if uses_mcp else None)
            transcript_dir = out.parent.parent / 'transcripts' / out.stem
            transcript_dir.mkdir(parents=True, exist_ok=True)
            suffix = f'-{condition}' if len(conditions) > 1 else ''
            path = transcript_dir / f'{task.id}{suffix}-run{run}.jsonl'
            path.write_text(''.join(json.dumps(step, ensure_ascii=False) + '\n' for step in agent['steps']))
            record['transcript'] = os.path.relpath(path, REPO)
        with out.open('a') as f:
            f.write(json.dumps(record, default=str) + '\n')
        print(f"run {run} {task.id:<16} {condition:<8} passed={check['passed']!s:<5} turns={agent.get('turns')} "
              f"input={record['total_input_tokens']} output={agent.get('output_tokens')} "
              f"cost={agent.get('cost_usd')} {agent.get('error', '')}"
              + (f'  kept: {project}' if keep else ''))
    return 0


def _median(values):
    values = [v for v in values if v is not None]
    return statistics.median(values) if values else None


def _records(files):
    return [json.loads(line) for path in files for line in Path(path).read_text().splitlines() if line.strip()]


def record_metrics(record):
    """The run metrics of a record: stored ones, else computed from its transcript (None without transcript)."""
    if record.get('metrics'):
        return record['metrics']
    path = REPO / record['transcript'] if record.get('transcript') else None
    if path is None or not path.exists():
        return None
    steps = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    return run_metrics(steps, MCP_SERVER if record['condition'] == 'mcp' else None)


MEASURES = {
    'cost USD': lambda r: r['agent'].get('cost_usd') or 0,
    'input tokens': lambda r: r['total_input_tokens'] or 0,
    'output tokens': lambda r: r['agent'].get('output_tokens') or 0,
    'turns': lambda r: r['agent'].get('turns') or 0,
}


def bootstrap_difference(records, condition, reference, measure, samples=5000, seed=1):
    """
    Difference of the totals of ``measure`` (``condition`` minus ``reference``), scaled to the reference's number
    of runs per task, with a bootstrap 95 % interval: runs are resampled with replacement within each task and
    condition. Only tasks that both conditions ran count. Returns ``(difference, low, high, relative)``.
    """
    import random
    by = {}
    for r in records:
        by.setdefault((r['condition'], r['task']), []).append(measure(r))
    tasks = sorted({t for c, t in by if c == condition} & {t for c, t in by if c == reference})
    if not tasks:
        return None

    def total(values_by_task, pick):
        result = 0.0
        for task in tasks:
            values, n_ref = values_by_task[task], len(by[(reference, task)])
            result += sum(pick(values) for _ in values) / len(values) * n_ref
        return result

    own = {t: by[(condition, t)] for t in tasks}
    ref = {t: by[(reference, t)] for t in tasks}
    point =sum(sum(own[t]) / len(own[t]) * len(ref[t]) for t in tasks) - sum(sum(ref[t]) for t in tasks)
    reference_total = sum(sum(ref[t]) for t in tasks)
    rng = random.Random(seed)
    diffs = sorted(total(own, rng.choice) - total(ref, rng.choice) for _ in range(samples))
    low, high = diffs[int(0.025 * samples)], diffs[int(0.975 * samples) - 1]
    return point, low, high, (point / reference_total if reference_total else None)


def is_held_out(record):
    """Whether a result belongs to a held-out task (older result files have no ``held_out`` field)."""
    if 'held_out' in record:
        return bool(record['held_out'])
    task = tasks_for('baseline').get(record['task'])
    return bool(task and task.held_out)


METRIC_COLUMNS = ['model_calls', 'start_context', 'tool_search_calls', 'mcp_tool_calls', 'manage_py_in_shell',
                  'failed_tool_calls', 'mcp_tool_seconds']


def cmd_summarize(args):
    records = _records(args.files)
    groups = {}
    for r in records:
        groups.setdefault((r['task'], r['condition']), []).append(r)
    header = '| task | condition | runs | passed | median input tokens | median output tokens | median turns | ' \
             'median cost USD |'
    lines = [header, '|' + '---|' * 8]
    for (task, condition), rs in sorted(groups.items()):
        lines.append('| {} | {} | {} | {}/{} | {} | {} | {} | {} |'.format(
            task, condition, len(rs), sum(r['passed'] for r in rs), len(rs),
            _median([r['total_input_tokens'] for r in rs]),
            _median([r['agent'].get('output_tokens') for r in rs]),
            _median([r['agent'].get('turns') for r in rs]),
            _median([r['agent'].get('cost_usd') for r in rs])))
    by_condition = {}
    for r in records:
        by_condition.setdefault(r['condition'], []).append(r)
    lines += ['', '| condition | runs | success | total input tokens | total output tokens | total turns | '
                  'total cost USD | claude versions |', '|---|---|---|---|---|---|---|---|']
    for condition, rs in sorted(by_condition.items()):
        versions = sorted({r.get('claude_version') or 'not recorded' for r in rs})
        lines.append('| {} | {} | {:.0%} | {} | {} | {} | {:.2f} | {} |'.format(
            condition, len(rs), sum(r['passed'] for r in rs) / len(rs), sum(r['total_input_tokens'] for r in rs),
            sum(r['agent'].get('output_tokens') or 0 for r in rs), sum(r['agent'].get('turns') or 0 for r in rs),
            sum(r['agent'].get('cost_usd') or 0 for r in rs), ', '.join(versions)))

    # Run metrics from the transcripts (means per run; start context: median)
    lines += ['', '| condition | runs with transcript | ' + ' | '.join(METRIC_COLUMNS) + ' |',
              '|---|---|' + '---|' * len(METRIC_COLUMNS)]
    for condition, rs in sorted(by_condition.items()):
        metrics = [m for m in (record_metrics(r) for r in rs) if m]
        if not metrics:
            continue
        cells = []
        for column in METRIC_COLUMNS:
            values = [m[column] for m in metrics if m.get(column) is not None]
            if not values:
                cells.append('-')
            elif column == 'start_context':
                cells.append(f'{statistics.median(values):.0f}')
            else:
                cells.append(f'{statistics.mean(values):.1f}')
        lines.append(f"| {condition} | {len(metrics)} | " + ' | '.join(cells) + ' |')

    reference = args.reference or (sorted(by_condition)[0] if len(by_condition) > 1 else None)
    if reference in by_condition and len(by_condition) > 1:
        lines += ['', f'Difference to {reference} (totals scaled to its runs per task; bootstrap 95 % interval, '
                      f'{args.samples} samples, runs resampled within each task; held-out tasks were not used to '
                      'tune the kit or the MCP server):', '',
                  '| tasks | condition | measure | difference | 95 % interval | relative |',
                  '|---|---|---|---|---|---|']
        sets = {name: [r for r in records if is_held_out(r) == (name == 'held-out')] for name in ('design', 'held-out')}
        sets = {name: rs for name, rs in sets.items() if rs}
        if len(sets) > 1:
            sets['all'] = records
        for set_name, set_records in sets.items():
            for condition in sorted(c for c in by_condition if c != reference):
                for name, measure in MEASURES.items():
                    result = bootstrap_difference(set_records, condition, reference, measure, args.samples)
                    if result is None:
                        continue
                    point, low, high, relative = result
                    f = '{:+,.2f}' if name == 'cost USD' else '{:+,.0f}'
                    lines.append(f'| {set_name} | {condition} | {name} | {f.format(point)} | {f.format(low)} to '
                                 f'{f.format(high)} | ' + (f'{relative:+.1%}' if relative is not None else '-') + ' |')
    print('\n'.join(lines))
    return 0


def cmd_analyze(args):
    """Where the turns and tokens go: tools, files, skills and commands per task (runs with --transcripts)."""
    from collections import Counter
    records = [r for r in _records(args.files) if 'activity' in r]
    if not records:
        sys.exit('No runs with transcripts (run with --transcripts)')
    for task, condition in sorted({(r['task'], r['condition']) for r in records}):
        runs = [r for r in records if r['task'] == task and r['condition'] == condition]
        print(f"\n## {task} / {condition} ({len(runs)} runs, median turns "
              f"{_median([r['agent'].get('turns') for r in runs])})")
        metrics = [m for m in (record_metrics(r) for r in runs) if m]
        if metrics:
            print('metrics (mean per run):', ', '.join(
                f"{c} {statistics.mean(m[c] for m in metrics if m.get(c) is not None):.1f}"
                for c in METRIC_COLUMNS if any(m.get(c) is not None for m in metrics)))
        tools = Counter()
        for r in runs:
            tools.update(r['activity']['tools'])
        print('tools:', ', '.join(f'{t} {n / len(runs):.1f}' for t, n in tools.most_common()))
        skills = Counter(s for r in runs for s in set(r['activity']['skills_read']))
        print('skills read (runs):', ', '.join(f'{s} {n}' for s, n in skills.most_common()) or '-')
        files = Counter(f.rsplit('library_site/', 1)[-1] for r in runs for f in r['activity']['files_read'])
        print('files read:', ', '.join(f'{f} ×{n}' for f, n in files.most_common(args.top)))
        commands = Counter(' '.join(c.split()[:4]) for r in runs for c in r['activity']['bash'])
        print('commands:', ', '.join(f'{c} ×{n}' for c, n in commands.most_common(args.top)))
        big = []
        for r in runs:
            steps = [json.loads(line) for line in (REPO / r['transcript']).read_text().splitlines()]
            big += [(s.get('result_chars', 0), s.get('tool'), s.get('input', '')[:80]) for s in steps if s.get('tool')]
        print('largest tool results:', '; '.join(f'{c} chars {t} {i}' for c, t, i in sorted(big, reverse=True)[:3]))
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='command', required=True)
    p = sub.add_parser('selftest', help='check every task with its reference solution (no agent)')
    p.add_argument('--task', action='append')
    p.add_argument('--set', default='all', choices=TASK_SETS, help='tasks without --task (default: all)')
    p.add_argument('--condition', default='baseline', choices=CONDITIONS)
    p.add_argument('--keep', action='store_true', help='keep the projects')
    p = sub.add_parser('seed', help='build one seeded project and print its path')
    p.add_argument('--task')
    p.add_argument('--condition', default='baseline', choices=CONDITIONS)
    p = sub.add_parser('run', help='run the agent on the tasks (costs API usage)')
    p.add_argument('--condition', default=['baseline'], type=_conditions,
                   help=f'one condition or several, comma-separated, run alternately ({", ".join(CONDITIONS)})')
    p.add_argument('--task', action='append')
    p.add_argument('--set', default='design', choices=TASK_SETS,
                   help='tasks without --task: design (default; the tasks the kit and MCP were tuned on), held-out '
                        'or all')
    p.add_argument('--runs', type=int, default=5, help='runs per task and condition (default: 5)')
    p.add_argument('--model', help='claude --model (default: the CLI default)')
    p.add_argument('--budget', type=float, default=3.0, help='max USD per run (claude --max-budget-usd)')
    p.add_argument('--timeout', type=int, default=1800, help='seconds per run')
    p.add_argument('--out', help='results file (default projects/agents-bench/results/<date>-<conditions>.jsonl)')
    p.add_argument('--keep', action='store_true', help='keep the projects')
    p.add_argument('--keep-failed', action='store_true', help='keep the projects of failed runs for inspection')
    p.add_argument('--transcripts', action='store_true',
                   help='record tool calls and context size per turn (projects/agents-bench/transcripts/; no file '
                        'contents)')
    p.add_argument('--permissions', default='restricted', choices=['restricted', 'bypass'],
                   help='restricted (default): file tools + python/ls/cat/git status|diff; bypass: no permission '
                        'checks, only in a container or VM')
    p.add_argument('--mcp-checkout', default=str(MCP_CHECKOUT),
                   help='condition mcp: the SimpleDomControlMCP checkout (run with uv run --locked)')
    p.add_argument('--mcp-timeout', type=int, default=300,
                   help='condition mcp: sdc-mcp --timeout, seconds per command of the server')
    p = sub.add_parser('summarize', help='medians per task, totals and run metrics per condition, differences with '
                                         'bootstrap intervals')
    p.add_argument('files', nargs='+')
    p.add_argument('--reference', help='condition the others are compared with (default: the first by name)')
    p.add_argument('--samples', type=int, default=5000, help='bootstrap samples (default: 5000)')
    p = sub.add_parser('analyze', help='tools, files, skills and commands per task (runs with --transcripts)')
    p.add_argument('files', nargs='+')
    p.add_argument('--top', type=int, default=8)
    args = parser.parse_args()
    return {'selftest': cmd_selftest, 'seed': cmd_seed, 'run': cmd_run, 'summarize': cmd_summarize,
            'analyze': cmd_analyze}[
        args.command](args)


if __name__ == '__main__':
    sys.exit(main())
