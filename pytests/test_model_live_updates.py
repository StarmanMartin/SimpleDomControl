"""Live updates of ``SDCModelConsumer``: ``on_update`` re-checks the filter of the last full load."""
import json
import os

import django
import pytest

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'SdcTest.settings')
django.setup()

from django.contrib.auth import get_user_model  # noqa: E402

from main_test.models import Author  # noqa: E402
from sdc_core.consumers import SDCModelConsumer  # noqa: E402

User = get_user_model()


def _consumer(user, live_query, ids, live_limit=None):
    """A consumer as after a full load with ``live_query``, without a WebSocket; sent messages are collected."""
    consumer = SDCModelConsumer.__new__(SDCModelConsumer)
    consumer.model_name = 'Author'
    consumer.model = Author
    consumer.model_id = None
    consumer.queryset = {}
    consumer.live_query = live_query
    consumer.live_limit = live_limit
    consumer._pinned_ids = set()
    consumer.ids = list(ids)
    consumer.scope = {'user': user, 'event_type': 'load'}
    consumer.sent = []
    consumer.send = lambda text_data=None, bytes_data=None: consumer.sent.append(json.loads(text_data))
    return consumer


def _event(instance, event_type='on_update'):
    return {'event_id': 'none', 'type': event_type, 'pk': instance.pk, 'args': {'data': '[]'}, 'is_error': False}


@pytest.fixture
def user(db):
    return User.objects.create_user(username='jane', password='x')


def test_update_of_a_row_that_starts_matching_the_filter_is_sent(user):
    author = Author.objects.create(name='A', age=2)
    consumer = _consumer(user, {'age': 1}, ids=[])

    Author.objects.filter(pk=author.pk).update(age=1)
    consumer.on_update(_event(author))

    assert [m['type'] for m in consumer.sent] == ['on_update']
    assert consumer.ids == [author.pk]


def test_update_of_a_row_that_stops_matching_the_filter_is_sent_as_delete(user):
    author = Author.objects.create(name='A', age=1)
    consumer = _consumer(user, {'age': 1}, ids=[author.pk])

    Author.objects.filter(pk=author.pk).update(age=2)
    consumer.on_update(_event(author))

    assert len(consumer.sent) == 1
    assert consumer.sent[0]['type'] == 'on_delete'
    assert consumer.sent[0]['pk'] == author.pk
    # Only the pk: the values of a row the user no longer sees are not sent.
    assert json.loads(consumer.sent[0]['args']['data']) == [{'pk': author.pk}]
    assert consumer.ids == []


def test_update_of_a_matching_tracked_row_is_sent(user):
    author = Author.objects.create(name='A', age=1)
    consumer = _consumer(user, {'age': 1}, ids=[author.pk])

    consumer.on_update(_event(author))

    assert [m['type'] for m in consumer.sent] == ['on_update']
    assert consumer.ids == [author.pk]


def test_update_of_an_untracked_row_outside_the_filter_is_not_sent(user):
    author = Author.objects.create(name='A', age=2)
    consumer = _consumer(user, {'age': 1}, ids=[])

    consumer.on_update(_event(author))

    assert consumer.sent == []
    assert consumer.ids == []


def test_update_of_an_untracked_row_after_a_limited_load_is_not_sent(user):
    author = Author.objects.create(name='A', age=1)
    consumer = _consumer(user, {'age': 1}, ids=[], live_limit=10)

    consumer.on_update(_event(author))

    assert consumer.sent == []
    assert consumer.ids == []


def test_update_of_a_tracked_row_is_sent_if_the_filter_check_fails(user):
    author = Author.objects.create(name='A', age=1)
    consumer = _consumer(user, {'age': 1}, ids=[author.pk])

    def broken(*args, **kwargs):
        raise RuntimeError('database gone')

    consumer._load_model = broken
    consumer.on_update(_event(author))

    assert [m['type'] for m in consumer.sent] == ['on_update']
    assert consumer.ids == [author.pk]


def test_update_of_a_row_loaded_by_id_outside_the_filter_is_sent(user):
    author = Author.objects.create(name='A', age=2)
    consumer = _consumer(user, {'age': 1}, ids=[author.pk])
    consumer._pinned_ids = {author.pk}

    consumer.on_update(_event(author))

    assert [m['type'] for m in consumer.sent] == ['on_update']
    assert consumer.ids == [author.pk]
