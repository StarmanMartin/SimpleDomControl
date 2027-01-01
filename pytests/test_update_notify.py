"""Live notifications from model signals and SdcManager.update() / aupdate()."""
import json
import os

import django
import pytest

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'SdcTest.settings')
django.setup()

from asgiref.sync import async_to_sync  # noqa: E402
from django.db import transaction  # noqa: E402
from django.db.models import F  # noqa: E402
from django.db.models.signals import post_save  # noqa: E402
from django.test import TestCase  # noqa: E402

from main_test.models import Author  # noqa: E402
from sdc_core import signals  # noqa: E402


@pytest.fixture
def on_commit():
    """Runs the ``on_commit`` callbacks at the end of the block (the test itself is never committed)."""
    return TestCase.captureOnCommitCallbacks


@pytest.fixture
def authors(db):
    return [Author.objects.create(name=name, age=1) for name in 'AB']


@pytest.fixture
def sent(authors, monkeypatch):
    """The group messages sent after the authors were created."""
    messages = []

    class Layer:
        async def group_send(self, group, message):
            messages.append((group, message))

    monkeypatch.setattr(signals, 'get_channel_layer', Layer)
    return messages


def test_update_does_not_notify_by_default(authors, sent, on_commit):
    with on_commit(execute=True):
        assert Author.objects.update(age=2) == 2
        assert Author.objects.update(age=3, sdc_notify=False) == 2
    assert sent == []


def test_update_notifies_each_row_with_the_new_values(authors, sent, on_commit):
    with on_commit(execute=True):
        # The rows no longer match the filter after the update
        assert Author.objects.filter(age=1).update(age=F('age') + 4, sdc_notify=True) == 2
        assert sent == []  # not before the commit
    assert [(group, m['type']) for group, m in sent] == [('Author', 'on_update')] * 2
    assert {m['pk'] for _, m in sent} == {a.pk for a in authors}
    assert [json.loads(m['args']['data'])[0]['fields']['age'] for _, m in sent] == [5, 5]


def test_update_notifies_only_matching_rows(authors, sent, on_commit):
    with on_commit(execute=True):
        Author.objects.filter(name='A').update(age=2, sdc_notify=True)
        Author.objects.filter(name='none').update(age=2, sdc_notify=True)
    assert [m['pk'] for _, m in sent] == [authors[0].pk]


def test_update_sends_no_post_save(authors, sent, on_commit):
    calls = []

    def receiver(**kwargs):
        calls.append(kwargs)

    post_save.connect(receiver, sender=Author)
    try:
        with on_commit(execute=True):
            Author.objects.update(age=2, sdc_notify=True)
    finally:
        post_save.disconnect(receiver, sender=Author)
    assert len(sent) == 2 and calls == []


def test_create_notifies_after_commit_with_the_saved_values(sent, on_commit):
    with on_commit(execute=True):
        with transaction.atomic():
            author = Author.objects.create(name='C', age=1)
            author.age = 2  # unsaved changes must not leak into the event
        assert sent == []
    assert [(m['type'], m['pk']) for _, m in sent] == [('on_create', author.pk)]
    assert json.loads(sent[0][1]['args']['data'])[0]['fields']['age'] == 1


def test_save_notifies_after_commit_but_bulk_update_does_not(authors, sent, on_commit):
    with on_commit(execute=True):
        authors[0].save()
        Author.objects.bulk_update(authors, ['age'])
        assert sent == []
    assert [(m['type'], m['pk']) for _, m in sent] == [('on_update', authors[0].pk)]


def test_delete_notifies_after_commit_with_the_original_pk(authors, sent, on_commit):
    pk = authors[0].pk
    with on_commit(execute=True):
        authors[0].delete()
        assert sent == []
    assert [(m['type'], m['pk']) for _, m in sent] == [('on_delete', pk)]
    assert json.loads(sent[0][1]['args']['data'])[0]['pk'] == pk


def test_rolled_back_model_signals_do_not_notify(authors, sent, on_commit):
    with on_commit(execute=True):
        with transaction.atomic():
            Author.objects.create(name='C', age=1)
            authors[0].save()
            authors[1].delete()
            transaction.set_rollback(True)
    assert sent == []


def test_rolled_back_update_does_not_notify(authors, sent, on_commit):
    with on_commit(execute=True):
        with pytest.raises(RuntimeError), transaction.atomic():
            Author.objects.update(age=2, sdc_notify=True)
            raise RuntimeError
    assert sent == []


def test_aupdate(authors, sent, on_commit):
    async def run():
        assert await Author.objects.filter(name='A').aupdate(age=2) == 1
        assert sent == []
        assert await Author.objects.filter(name='A').aupdate(age=3, sdc_notify=True) == 1

    with on_commit(execute=True):
        async_to_sync(run)()
    assert [(m['type'], m['pk']) for _, m in sent] == [('on_update', authors[0].pk)]
