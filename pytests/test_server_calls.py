"""Server calls (``serverCall``) over the WebSocket (``SDCConsumer``) and the HTTP fallback (``SDCView.dispatch``)."""
import asyncio
import json
import os
import threading
from types import SimpleNamespace

import django
import pytest

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'SdcTest.settings')
django.setup()

from asgiref.sync import async_to_sync  # noqa: E402
from channels.testing import WebsocketCommunicator  # noqa: E402
from django.contrib.auth import get_user_model  # noqa: E402
from django.test import RequestFactory  # noqa: E402

from sdc_core import consumers  # noqa: E402
from sdc_core.consumers import SDCConsumer  # noqa: E402
from sdc_core.sdc_extentions.response import send_progress  # noqa: E402
from sdc_core.sdc_extentions.views import SDCView  # noqa: E402

STATE = {}


class Calls(SDCView):
    def wait(self, channel, **kwargs):
        return STATE['event'].wait(timeout=3)

    def release(self, channel, **kwargs):
        STATE['event'].set()
        return 'released'

    async def sleep(self, channel, **kwargs):
        try:
            STATE['started'].set()
            await asyncio.sleep(10)
        finally:
            STATE['finished'] = True

    def count_users(self, channel, **kwargs):
        yield get_user_model().objects.count()      # the ORM in a generator: must not run on the event loop
        STATE['tail'] = get_user_model().objects.count()

    async def async_gen(self, channel, **kwargs):
        yield 'first'
        STATE['tail'] = 'done'

    def failing_tail(self, channel, **kwargs):
        yield 'result'
        raise RuntimeError('tail failed')

    def gen_error(self, channel, **kwargs):
        yield {'is_error': True, 'msg': 'nope'}

    def progress(self, channel, **kwargs):
        for step in range(3):
            send_progress(channel, {'step': step})
        return 'done'

    async def async_progress(self, channel, **kwargs):
        for step in range(3):
            await send_progress(channel, {'step': step})
        return 'done'

    def reused_progress(self, channel, **kwargs):
        state = {'step': 0}
        for step in range(3):
            state['step'] = step
            send_progress(channel, state)
        return 'done'

    def wrong_channel(self, channel, **kwargs):
        send_progress(object(), 1)


@pytest.fixture(autouse=True)
def calls_view(monkeypatch):
    STATE.clear()
    monkeypatch.setattr(consumers, 'import_function', lambda path: Calls)


def _call(id, function, **args):
    return {'event': 'sdc_call', 'id': id, 'app': 'main_test', 'controller': 'calls', 'function': function,
            'args': args}


async def _socket():
    communicator = WebsocketCommunicator(SDCConsumer.as_asgi(), '/sdc_ws/ws/')
    communicator.scope['user'] = SimpleNamespace(pk=1, is_authenticated=True)
    connected, _ = await communicator.connect()
    assert connected
    return communicator


def _session(*calls):
    """Sends all calls at once and returns the replies by id."""
    async def run():
        communicator = await _socket()
        for call in calls:
            await communicator.send_json_to(call)
        replies = {}
        for _ in calls:
            reply = await communicator.receive_json_from(timeout=5)
            replies[reply['id']] = reply
        await asyncio.sleep(0.2)  # let generator tails finish
        await communicator.disconnect()
        return replies

    return async_to_sync(run)()


def test_a_long_call_does_not_block_later_calls_of_the_socket():
    STATE['event'] = threading.Event()
    replies = _session(_call(1, 'wait'), _call(2, 'release'))
    assert replies[2]['data'] == 'released'
    assert replies[1]['data'] is True  # released by call 2 while call 1 was still running


def test_sync_calls_of_different_sockets_do_not_share_one_thread():
    """Without a thread-sensitive context per call, all sync calls of the process run in one thread."""
    STATE['event'] = threading.Event()

    async def run():
        first, second = await _socket(), await _socket()
        await first.send_json_to(_call(1, 'wait'))
        await asyncio.sleep(0.2)
        await second.send_json_to(_call(2, 'release'))
        released = await second.receive_json_from(timeout=5)
        waited = await first.receive_json_from(timeout=5)
        await first.disconnect()
        await second.disconnect()
        return waited, released

    waited, released = async_to_sync(run)()
    assert released['data'] == 'released' and waited['data'] is True


def test_disconnect_cancels_running_async_calls():
    STATE['started'] = asyncio.Event()

    async def run():
        communicator = await _socket()
        await communicator.send_json_to(_call(1, 'sleep'))
        await asyncio.wait_for(STATE['started'].wait(), 2)
        await communicator.disconnect()
        await asyncio.sleep(0.1)

    async_to_sync(run)()
    assert STATE['finished'] is True


def test_generator_result_and_tail_may_use_the_orm(django_test_db):
    replies = _session(_call(1, 'count_users'))
    assert replies[1]['type'] == 'sdc_recall' and isinstance(replies[1]['data'], int)
    assert STATE['tail'] == replies[1]['data']


def test_async_generator():
    replies = _session(_call(1, 'async_gen'))
    assert replies[1]['data'] == 'first' and STATE['tail'] == 'done'


def test_error_in_generator_tail_keeps_the_result(caplog):
    replies = _session(_call(1, 'failing_tail'))
    assert replies[1]['data'] == 'result' and not replies[1]['is_error']
    assert 'tail failed' in caplog.text


def test_generator_can_reject():
    replies = _session(_call(1, 'gen_error'))
    assert replies[1]['is_error'] and replies[1]['msg'] == 'nope'


def _messages(call):
    """All messages of one call, up to and including its result."""
    async def run():
        communicator = await _socket()
        await communicator.send_json_to(call)
        messages = []
        while not messages or messages[-1]['type'] == 'sdc_progress':
            messages.append(await communicator.receive_json_from(timeout=5))
        await communicator.disconnect()
        return messages

    return async_to_sync(run)()


@pytest.mark.parametrize('function', ['progress', 'async_progress'])
def test_progress_is_sent_before_the_result(function):
    messages = _messages(_call(7, function))
    assert [(m['type'], m['id'], m['data']) for m in messages] == [
        ('sdc_progress', 7, {'step': 0}), ('sdc_progress', 7, {'step': 1}), ('sdc_progress', 7, {'step': 2}),
        ('sdc_recall', 7, 'done')]


def test_progress_needs_the_channel_of_the_call():
    messages = _messages(_call(1, 'wrong_channel'))
    assert len(messages) == 1 and messages[0]['is_error']


# ------------------------------------------------------------------ HTTP fallback
def _http_response(function):
    request = RequestFactory().post('/sdc_view/main_test/calls', {
        '_method': 'sdc_server_call', '_sdc_func_name': function, 'data': json.dumps({})})
    request.user = SimpleNamespace(pk=1, is_authenticated=True)
    return json.loads(Calls.as_view()(request).content)


def _http(function):
    return _http_response(function)['_return_data']


@pytest.mark.parametrize('function', ['progress', 'async_progress'])
def test_http_progress_is_sent_with_the_result(function):
    response = _http_response(function)
    assert response['_return_data'] == 'done'
    assert response['_sdc_progress'] == [{'step': 0}, {'step': 1}, {'step': 2}]


def test_http_progress_keeps_the_value_at_the_time_of_the_call():
    assert _http_response('reused_progress')['_sdc_progress'] == [{'step': 0}, {'step': 1}, {'step': 2}]


def test_http_without_progress_has_no_progress_key():
    STATE['event'] = threading.Event()
    assert '_sdc_progress' not in _http_response('release')


def test_http_generator(django_test_db):
    assert _http('count_users') == STATE['tail']


def test_http_async_generator():
    assert _http('async_gen') == 'first' and STATE['tail'] == 'done'


def test_http_error_in_generator_tail_keeps_the_result(caplog):
    assert _http('failing_tail') == 'result'
    assert 'tail failed' in caplog.text
