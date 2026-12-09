"""The statistics and metrics of the agent benchmark harness (scripts/agent_bench); no agent is started."""
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'agent_bench'))

import agent  # noqa: E402
import bench  # noqa: E402


def _event(kind, **data):
    return json.dumps({'type': kind, **data})


STREAM = [
    _event('system', subtype='init', mcp_servers=[{'name': 'sdc-dev', 'status': 'connected'}]),
    _event('assistant', message={'id': 'm1', 'usage': {'input_tokens': 10, 'cache_read_input_tokens': 20000},
                                 'content': [{'type': 'tool_use', 'id': 't1', 'name': 'ToolSearch',
                                              'input': {'query': 'select:x'}}]}),
    _event('user', message={'content': [{'type': 'tool_result', 'tool_use_id': 't1', 'content': ''}]}),
    _event('assistant', message={'id': 'm2', 'usage': {'input_tokens': 10, 'cache_read_input_tokens': 21000},
                                 'content': [{'type': 'tool_use', 'id': 't2', 'name': 'mcp__sdc-dev__sdc_check',
                                              'input': {}},
                                             {'type': 'tool_use', 'id': 't3', 'name': 'Bash',
                                              'input': {'command': 'python manage.py sdc_tokens list'}}]}),
    _event('user', message={'content': [{'type': 'tool_result', 'tool_use_id': 't2', 'content': 'ok'},
                                         {'type': 'tool_result', 'tool_use_id': 't3', 'content': 'x',
                                          'is_error': True}]}),
    _event('assistant', message={'id': 'm3', 'usage': {'input_tokens': 5}, 'content': [{'type': 'text',
                                                                                         'text': 'Done.'}]}),
    _event('result', num_turns=3, total_cost_usd=0.1, usage={}),
]


def test_stream_timings_and_metrics():
    times = [0.0, 1.0, 1.5, 2.0, 5.25, 6.0, 6.1]
    result, steps = agent.parse_stream('\n'.join(STREAM), times)
    check = next(s for s in steps if s.get('tool') == 'mcp__sdc-dev__sdc_check')
    assert check['at'] == 2.0 and check['duration_s'] == 3.25
    assert result['mcp_servers'][0]['status'] == 'connected'
    metrics = agent.run_metrics(steps, 'sdc-dev')
    assert metrics == {'model_calls': 3, 'start_context': 20010, 'tool_calls': 3, 'tool_search_calls': 1,
                       'mcp_tool_calls': 1, 'manage_py_in_shell': 1, 'failed_tool_calls': 1,
                       'mcp_tool_seconds': 3.2}


def test_stream_without_or_with_mismatched_times_has_no_durations():
    for times in (None, [0.0]):
        _, steps = agent.parse_stream('\n'.join(STREAM), times)
        assert all('duration_s' not in s and 'at' not in s for s in steps)
        assert agent.run_metrics(steps)['mcp_tool_seconds'] is None


def test_schedule_alternates_the_order_of_the_conditions():
    order = bench.schedule(['a', 'b'], ['kit', 'mcp'], 2)
    assert order == [(1, 'a', 'kit'), (1, 'a', 'mcp'), (1, 'b', 'mcp'), (1, 'b', 'kit'),
                     (2, 'a', 'mcp'), (2, 'a', 'kit'), (2, 'b', 'kit'), (2, 'b', 'mcp')]


def test_conditions_argument():
    assert bench._conditions('kit, mcp') == ['kit', 'mcp']
    for bad in ('', 'kit,kit', 'kit,nope'):
        with pytest.raises(Exception):
            bench._conditions(bad)


def _record(condition, task, cost):
    return {'condition': condition, 'task': task, 'agent': {'cost_usd': cost}, 'total_input_tokens': 0}


def test_bootstrap_difference_scales_to_the_reference_runs():
    records = [_record('kit', 'a', 1.0), _record('kit', 'a', 1.0), _record('kit', 'b', 2.0),
               _record('mcp', 'a', 0.5), _record('mcp', 'b', 2.0), _record('mcp', 'b', 2.0),
               _record('mcp', 'c', 9.0)]  # task c has no reference runs and is left out
    point, low, high, relative = bench.bootstrap_difference(records, 'mcp', 'kit', bench.MEASURES['cost USD'],
                                                            samples=200)
    # mcp scaled to kit's runs: a 0.5 x 2 + b 2.0 x 1 = 3.0; kit: 1 + 1 + 2 = 4.0
    assert point == pytest.approx(-1.0)
    assert low == pytest.approx(-1.0) and high == pytest.approx(-1.0)  # no spread within the tasks
    assert relative == pytest.approx(-0.25)
    assert bench.bootstrap_difference(records, 'free', 'kit', bench.MEASURES['cost USD']) is None
