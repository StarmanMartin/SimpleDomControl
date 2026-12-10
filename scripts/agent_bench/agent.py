"""Runs Claude Code headless in a benchmark project and returns its usage (see agents.architecture.md, 3)."""
import json
import re
import subprocess
import threading
import time

from project import env_for


# Tools of the "restricted" mode: file tools (edits only inside the project, acceptEdits) and a few shell commands.
# Anything else is denied without a prompt (-p mode), and the agent has to do without it.
RESTRICTED_TOOLS = ['Read', 'Edit', 'Write', 'Glob', 'Grep',
                    'Bash(python:*)', 'Bash(python3:*)', 'Bash(ls:*)', 'Bash(cat:*)', 'Bash(head:*)',
                    'Bash(git status:*)', 'Bash(git diff:*)']


def permission_args(mode, extra_tools=()):
    if mode == 'restricted':
        return ['--permission-mode', 'acceptEdits', '--allowedTools', ','.join([*RESTRICTED_TOOLS, *extra_tools])]
    if mode == 'bypass':
        return ['--permission-mode', 'bypassPermissions']
    raise ValueError(f'Unknown permission mode {mode}')


def run_claude(project, prompt, model, budget_usd, timeout_s=1800, extra_args=(), permissions='restricted',
               transcript=False, mcp_config=None, mcp_server=None):
    """
    Runs ``claude -p`` in ``project`` and returns a dict with turns, tokens, cost, duration and the final message.
    User settings, hooks and MCP servers (other than ``mcp_config``) are not loaded. ``permissions``:
    ``restricted`` (default: file tools and the commands in ``RESTRICTED_TOOLS``) or ``bypass``
    (no permission checks; only in a container or VM).
    ``transcript``: also return ``steps`` (see ``parse_stream``), using the stream-json output.
    ``mcp_config``: an MCP config file for ``--mcp-config`` (still with ``--strict-mcp-config``); the tools of the
    server ``mcp_server`` are added to the restricted allow-list. With ``transcript``, ``mcp_servers`` holds the
    status of each configured server at the start of the session (``connected``, ``failed``, ...).
    """
    output_format = ['--output-format', 'stream-json', '--verbose'] if transcript else ['--output-format', 'json']
    # The server's tools and Claude Code's tools that read MCP resources (the SDC guidance is served as resources)
    extra_tools = [f'mcp__{mcp_server}', 'ListMcpResourcesTool', 'ReadMcpResourceTool'] \
        if mcp_config and mcp_server else []
    command = ['claude', '-p', prompt, *output_format, *permission_args(permissions, extra_tools),
               '--setting-sources', 'project,local',
               '--strict-mcp-config', '--no-session-persistence',
               '--max-budget-usd', str(budget_usd)]
    if mcp_config:
        command += ['--mcp-config', str(mcp_config)]
    if model:
        command += ['--model', model]
    command += list(extra_args)
    started = time.monotonic()
    try:
        if transcript:
            # Read the stream as it arrives, so that every event gets its time (durations of tool calls)
            result, times = _run_streaming(command, project, timeout_s, started)
        else:
            result, times = subprocess.run(command, cwd=project, env=env_for(project), stdin=subprocess.DEVNULL,
                                           capture_output=True, text=True, timeout=timeout_s), None
    except subprocess.TimeoutExpired:
        return {'error': f'timeout after {timeout_s} s', 'wall_s': round(time.monotonic() - started, 1)}
    wall = round(time.monotonic() - started, 1)
    steps = None
    try:
        if transcript:
            data, steps = parse_stream(result.stdout, times)
        else:
            data = json.loads(result.stdout)
    except ValueError:
        return {'error': f'no JSON output (exit {result.returncode})', 'stderr': result.stderr[-2000:],
                'stdout': result.stdout[-2000:], 'wall_s': wall}
    usage = data.get('usage') or {}
    extra = {'steps': steps} if steps is not None else {}
    return {**extra,
        'is_error': data.get('is_error'),
        'subtype': data.get('subtype'),
        'turns': data.get('num_turns'),
        'cost_usd': data.get('total_cost_usd'),
        'duration_ms': data.get('duration_ms'),
        'wall_s': wall,
        'input_tokens': usage.get('input_tokens'),
        'cache_creation_input_tokens': usage.get('cache_creation_input_tokens'),
        'cache_read_input_tokens': usage.get('cache_read_input_tokens'),
        'output_tokens': usage.get('output_tokens'),
        'model_usage': data.get('modelUsage'),
        'final_message': (data.get('result') or '')[-1500:],
        **({'mcp_servers': {s.get('name'): s.get('status') for s in data['mcp_servers']}}
           if data.get('mcp_servers') is not None else {}),
    }


def _run_streaming(command, project, timeout_s, started):
    """
    Runs ``command`` and reads its stdout line by line. Returns a ``CompletedProcess`` and the seconds since
    ``started`` at which each stdout line arrived. Raises ``TimeoutExpired`` after ``timeout_s``.
    """
    process = subprocess.Popen(command, cwd=project, env=env_for(project), stdin=subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    timer = threading.Timer(timeout_s, process.kill)
    stderr = []
    reader = threading.Thread(target=lambda: stderr.append(process.stderr.read()), daemon=True)
    timer.start()
    reader.start()
    lines, times = [], []
    try:
        for line in process.stdout:
            lines.append(line)
            times.append(round(time.monotonic() - started, 3))
        process.wait()
    finally:
        timer.cancel()
    reader.join(5)
    if process.returncode == -9 and time.monotonic() - started >= timeout_s:
        raise subprocess.TimeoutExpired(command, timeout_s)
    return subprocess.CompletedProcess(command, process.returncode, ''.join(lines), ''.join(stderr)), times


def claude_version():
    """``claude --version`` (e.g. ``2.1.339 (Claude Code)``), or None."""
    try:
        out = subprocess.run(['claude', '--version'], capture_output=True, text=True, timeout=60).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return None
    return out or None


def total_input(agent):
    """All input tokens of a run (uncached, cache writes and cache reads)."""
    return sum(agent.get(key) or 0 for key in
               ('input_tokens', 'cache_creation_input_tokens', 'cache_read_input_tokens'))


def _short(value, limit=300):
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    return text if len(text) <= limit else text[:limit] + '…'


def _result_size(content):
    if isinstance(content, str):
        return len(content)
    if isinstance(content, list):
        return sum(len(item.get('text', '')) for item in content if isinstance(item, dict))
    return 0


def parse_stream(stdout, times=None):
    """
    The final result object and a compact list of steps from ``claude -p --output-format stream-json --verbose``:
    ``{'turn', 'context', 'tool', 'input'}`` per tool call (``context``: input tokens of that model request,
    ``input``: the tool input shortened), ``{'result_chars', 'error'}`` added from the tool result, and
    ``{'turn', 'context', 'text_chars'}`` for answers without tools. File contents are not stored.
    ``times``: seconds at which each line of ``stdout`` arrived; then a tool call also gets ``at`` (start) and
    ``duration_s`` (until its result arrived), and an answer ``at``.
    """
    result, steps, by_id, turn, last_message = None, [], {}, 0, object()
    mcp_servers = None
    lines = stdout.splitlines()
    if times is not None and len(times) != len(lines):
        times = None
    for index, line in enumerate(lines):
        at = times[index] if times is not None else None
        line = line.strip()
        if not line.startswith('{'):
            continue
        event = json.loads(line)
        kind = event.get('type')
        if kind == 'system' and event.get('subtype') == 'init':
            mcp_servers = event.get('mcp_servers')
        elif kind == 'result':
            result = event
        elif kind == 'assistant':
            message = event.get('message') or {}
            usage = message.get('usage') or {}
            context = sum(usage.get(k) or 0 for k in
                          ('input_tokens', 'cache_creation_input_tokens', 'cache_read_input_tokens'))
            # One model response may arrive as several events (one per content block) with the same id
            if message.get('id') is None or message.get('id') != last_message:
                turn += 1
            last_message = message.get('id')
            content = message.get('content') or []
            tools = [c for c in content if isinstance(c, dict) and c.get('type') == 'tool_use']
            for call in tools:
                step = {'turn': turn, 'context': context, 'tool': call.get('name'),
                        'input': _short(call.get('input'))}
                if at is not None:
                    step['at'] = at
                steps.append(step)
                by_id[call.get('id')] = step
            if not tools:
                text = sum(len(c.get('text', '')) for c in content if isinstance(c, dict))
                steps.append({'turn': turn, 'context': context, 'text_chars': text,
                              **({'at': at} if at is not None else {})})
        elif kind == 'user':
            for item in (event.get('message') or {}).get('content') or []:
                if isinstance(item, dict) and item.get('type') == 'tool_result' and item.get('tool_use_id') in by_id:
                    step = by_id[item['tool_use_id']]
                    step['result_chars'] = _result_size(item.get('content'))
                    if at is not None and 'at' in step:
                        step['duration_s'] = round(at - step['at'], 3)
                    if item.get('is_error'):
                        step['error'] = True
    if result is None:
        raise ValueError('no result event in the stream')
    if mcp_servers is not None:
        result = {**result, 'mcp_servers': mcp_servers}
    return result, steps


def summarize_steps(steps):
    """Counts per tool, files read, skills read and shell commands of one run."""
    tools, files, skills, commands = {}, [], [], []
    for step in steps or []:
        tool = step.get('tool')
        if not tool:
            continue
        tools[tool] = tools.get(tool, 0) + 1
        try:
            data = json.loads(step['input']) if step['input'].startswith('{') else {}
        except ValueError:
            data = {}
        path = data.get('file_path') or data.get('path') or ''
        if tool == 'Read' and path:
            files.append(path)
            if '/.claude/skills/' in path or path.startswith('.claude/skills/'):
                skills.append(path.split('.claude/skills/', 1)[1])
        elif tool == 'Skill':
            skills.append(data.get('skill') or data.get('name') or step['input'])
        elif tool == 'Bash':
            command = data.get('command') or step['input']
            commands.append(command)
            # Skills read with cat/grep/sed instead of the Read tool
            skills += sorted(set(re.findall(r'\.claude/skills/([\w-]+/[\w./-]+\.md)', command)))
    return {'tools': tools, 'files_read': files, 'skills_read': skills, 'bash': commands}


MANAGE_PY = re.compile(r'manage\.py\s+(sdc_\w+|shell|test|makemigrations|migrate|showmigrations)\b')


def run_metrics(steps, mcp_server=None):
    """
    Metrics of one run from its transcript steps: model calls, start context, ToolSearch calls, calls of the MCP
    server's tools (``mcp_server``, or all ``mcp__`` tools), ``manage.py`` commands run in Bash (for ``mcp`` the
    shell fallbacks; for ``kit`` the intended way),
    failed tool calls, and the seconds spent in MCP tool calls (only for transcripts with timings).
    """
    steps = steps or []
    prefix = f'mcp__{mcp_server}__' if mcp_server else 'mcp__'
    calls = [s for s in steps if s.get('tool')]
    mcp_calls = [s for s in calls if s['tool'].startswith(prefix)]
    fallbacks = 0
    for s in calls:
        if s['tool'] != 'Bash':
            continue
        try:
            command = json.loads(s['input']).get('command', '') if s['input'].startswith('{') else s['input']
        except ValueError:
            command = s['input']
        fallbacks += bool(MANAGE_PY.search(command))
    timed = [s['duration_s'] for s in mcp_calls if 'duration_s' in s]
    return {
        'model_calls': max((s['turn'] for s in steps), default=0),
        'start_context': steps[0]['context'] if steps else None,
        'tool_calls': len(calls),
        'tool_search_calls': sum(s['tool'] == 'ToolSearch' for s in calls),
        'mcp_tool_calls': len(mcp_calls),
        'manage_py_in_shell': fallbacks,
        'failed_tool_calls': sum(bool(s.get('error')) for s in calls),
        'mcp_tool_seconds': round(sum(timed), 1) if timed else None,
    }
