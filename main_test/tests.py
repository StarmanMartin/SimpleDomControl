import json
import os
import tempfile
from pathlib import Path
from urllib.parse import urlencode

from channels.db import database_sync_to_async
from channels.testing import WebsocketCommunicator
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.files import File
from django.test import TestCase, TransactionTestCase
from django.contrib.auth.models import Group
from django.test.client import Client
from django.test.utils import override_settings
import yaml

from SdcTest.asgi import application
from main_test.models import Author, Book, BookSearchForm, AuthorSearchForm, BookContent
from main_test.test_utils import AuthWebsocketCommunicator, WithMockedElementTest

from sdc_core.sdc_extentions.search import handle_search_form

User = get_user_model()

# Create your tests here.
class AccessRightsTest(TestCase):
    users: dict[str, str] = {'admin': 'None', 'staff': 'None', 'editor': 'None', 'user': 'None'}
    passowrd = '12345'

    def setUp(self):
        editor_grop, created = Group.objects.get_or_create(name='Editor')

        user: User = User.objects.create(username='testuser')
        user.set_password(self.passowrd)
        user.save()
        self.users['user'] = user.username

        user: User = User.objects.create(username='teststaff')
        user.set_password(self.passowrd)
        user.save()
        user.is_staff = True
        user.save()
        self.users['staff'] = user.username

        user: User = User.objects.create(username='testeditor')
        user.set_password(self.passowrd)
        user.groups.add(editor_grop)
        user.save()
        self.users['editor'] = user.username

        user: User = User.objects.create_superuser(username='testadmin')
        user.set_password(self.passowrd)
        user.save()
        self.users['admin'] = user.username

    def send_request(self, username, url_path):
        """Send request for different users"""
        c = Client()

        # You'll need to log him in before you can send requests through the client
        c.login(username=username, password=self.passowrd)
        return c.get(f'/sdc_view/main_test/{url_path}', {'_method': 'content'})

    def test_logged_in(self):
        for (user, username) in self.users.items():
            res = self.send_request(username, 'logged_in')
            self.assertEqual(res.status_code, 200)

    def test_editor_no_staff(self):
        res = self.send_request(self.users['editor'], 'editor_no_staff')
        self.assertEqual(res.status_code, 200)

        res = self.send_request(self.users['admin'], 'editor_no_staff')
        self.assertEqual(res.status_code, 200)

        res = self.send_request(self.users['staff'], 'editor_no_staff')
        self.assertEqual(res.status_code, 301)

        res = self.send_request(self.users['user'], 'editor_no_staff')
        self.assertEqual(res.status_code, 301)

    def test_editor_and_staff(self):
        res = self.send_request(self.users['editor'], 'editor_and_staff')
        self.assertEqual(res.status_code, 200)

        res = self.send_request(self.users['admin'], 'editor_and_staff')
        self.assertEqual(res.status_code, 200)

        res = self.send_request(self.users['staff'], 'editor_and_staff')
        self.assertEqual(res.status_code, 200)

        res = self.send_request(self.users['user'], 'editor_and_staff')
        self.assertEqual(res.status_code, 301)

    def test_staff_and_admin(self):
        res = self.send_request(self.users['editor'], 'staff_and_admin')
        self.assertEqual(res.status_code, 301)

        res = self.send_request(self.users['admin'], 'staff_and_admin')
        self.assertEqual(res.status_code, 200)

        res = self.send_request(self.users['staff'], 'staff_and_admin')
        self.assertEqual(res.status_code, 200)

        res = self.send_request(self.users['user'], 'staff_and_admin')
        self.assertEqual(res.status_code, 301)

    def test_admin_only(self):
        res = self.send_request(self.users['editor'], 'admin_only')
        self.assertEqual(res.status_code, 301)

        res = self.send_request(self.users['admin'], 'admin_only')
        self.assertEqual(res.status_code, 200)

        res = self.send_request(self.users['staff'], 'admin_only')
        self.assertEqual(res.status_code, 301)

        res = self.send_request(self.users['user'], 'admin_only')
        self.assertEqual(res.status_code, 301)

    def test_main_view(self):
        for (user, username) in self.users.items():
            res = self.send_request(username, 'main_view')
            self.assertEqual(res.status_code, 200)
        c = Client()
        res = c.get(f'/sdc_view/main_test/main_view', {'_method': 'content'})
        self.assertEqual(res.status_code, 403)


class SearchTest(TestCase, WithMockedElementTest):
    def setUp(self):
        self.set_up_elements()

    def test_search_book(self):
        form = BookSearchForm(data={'search': 'story',
                                    'order_by': 'title',
                                    'range_start': 0,
                                    '_method': 'search'})

        res = handle_search_form(Book.objects, form, range=20)
        books = list(res['instances'].values_list('title', flat=True))
        self.assertListEqual(books, ['The black story', 'The green story'])

    def test_search_book_by_author(self):
        form = BookSearchForm(data={'search': 'Martin',
                                    'order_by': 'title',
                                    'range_start': 0,
                                    '_method': 'search'})

        res = handle_search_form(Book.objects, form, range=20)
        books = list(res['instances'].values_list('title', flat=True))
        self.assertListEqual(books, ['How to read', 'My super Book', 'Nothing to do'])

    def test_search_author(self):
        form = AuthorSearchForm(data={'search': 'Nothing to do',
                                      'order_by': 'age',
                                      'range_start': 0,
                                      '_method': 'search'})

        res = handle_search_form(Author.objects, form, range=20)
        books = list(res['instances'].values_list('name', flat=True))
        self.assertListEqual(books, ['Martin'])

    def test_search_order_author(self):
        form = AuthorSearchForm(data={'search': 'Artin',
                                      'order_by': 'age',
                                      'range_start': 0,
                                      '_method': 'search'})

        res = handle_search_form(Author.objects, form, range=20)
        books = list(res['instances'].values_list('name', flat=True))
        self.assertEqual(books[0], 'Martin')

        form = AuthorSearchForm(data={'search': 'Artin',
                                      'order_by': 'name',
                                      'range_start': 0,
                                      '_method': 'search'})

        res = handle_search_form(Author.objects, form, range=20)
        books = list(res['instances'].values_list('name', flat=True))
        self.assertEqual(books[0], 'Artin')


class ServerCallTest(TestCase):
    def setUp(self) -> None:
        password = "asd"
        self.user: User = User.objects.create_superuser(username='testuser')
        self.user.set_password(password)
        self.user.save()

    async def test_my_consumer(self):
        communicator = AuthWebsocketCommunicator(application, "/sdc_ws/ws/", user=self.user)

        connected, subprotocol = await communicator.connect()
        self.assertTrue(connected)
        args = {"a": 1, "b": True, "c": "Hallo"}

        await communicator.send_json_to({
            "event": 'sdc_call',
            "id": 123,
            "controller": "main-view",
            "app": "main_test",
            "function": "test_echo_call",
            "args": args
        })

        # Test on connection welcome message
        message = await communicator.receive_from()
        self.assertEqual(json.loads(message)['link'], '<a href="/logged-in">Redirector</a>', )

        message = await communicator.receive_from()
        self.assertDictEqual(json.loads(message)['data'], args)
        await communicator.disconnect()

    @override_settings(DEBUG=True)
    async def test_my_error_consumer(self):
        communicator = WebsocketCommunicator(application, "/sdc_ws/ws/")
        connected, subprotocol = await communicator.connect()
        self.assertTrue(connected)
        args = {"a": 1, "b": True, "c": "Hallo"}

        await communicator.send_json_to({
            "event": 'sdc_call',
            "id": 123,
            "controller": "mainview",
            "app": "main_test",
            "function": "test_echo_call",
            "args": args
        })

        # Test on connection welcome message
        message = await communicator.receive_from()
        self.assertTrue("module 'main_test.sdc_views' has no attribute 'Mainview'" in message)

        await communicator.send_json_to({
            "event": 'sdccall',
            "id": 123,
            "controller": "main_view",
            "app": "main_test",
            "function": "test_echo_call",
            "args": args
        })

        # Test on connection welcome message
        message = await communicator.receive_from()
        self.assertTrue("event must be sdc_call" in message)

        await communicator.send_json_to({
            "event": 'sdc_call',
            "id": 123,
            "controller": "main-view",
            "app": "main_test",
            "function": "test_echo_call",
            "args": args
        })

        # Test on connection welcome message
        message = await communicator.receive_from()
        self.assertTrue("403 Not allowed" in message)


@database_sync_to_async
def _write_and_notify(write, **kwargs):
    """Run the live update callbacks in the writer's thread, since TestCase never commits."""
    with TestCase.captureOnCommitCallbacks(execute=True):
        return write(**kwargs)


class ServerModelTest(TestCase, WithMockedElementTest):
    def setUp(self) -> None:
        self.set_up_elements()
        password = "asd"
        self.user: User = User.objects.create(username='testuser')
        self.user.set_password(password)
        self.user.save()
        with open('./main_test/Assets/TEST_FIXED.txt', 'r') as f:
            BookContent.objects.create(user=self.user, text = File(f))

    async def test_connect(self):
        communicator = AuthWebsocketCommunicator(application, "/sdc_ws/model/Author", user=self.user)
        connected, subprotocol = await communicator.connect()
        self.assertTrue(connected)
        await communicator.send_json_to({
            "event": 'model',
            "event_type": 'connect',
            "event_id": 'id',
            "args": {
                "model_name": "Author",
                "model_query": {}
            }
        })
        message = await communicator.receive_from()
        self.assertFalse(json.loads(message)["is_error"])

    async def test_delete_is_pushed_as_on_delete(self):
        communicator = AuthWebsocketCommunicator(application, "/sdc_ws/model/Author", user=self.user)
        connected, subprotocol = await communicator.connect()
        self.assertTrue(connected)
        for event_type in ('connect', 'load'):
            await communicator.send_json_to({
                "event": 'model',
                "event_type": event_type,
                "event_id": event_type,
                "args": {
                    "model_name": "Author",
                    "model_query": {}
                }
            })
            loaded = json.loads(await communicator.receive_from())
        pk = json.loads(loaded['args']['data'])[0]['pk']

        await _write_and_notify(lambda: Author.objects.get(pk=pk).delete())
        message = json.loads(await communicator.receive_from())
        self.assertEqual(message['type'], 'on_delete')
        self.assertEqual(message['pk'], pk)
        self.assertEqual(json.loads(message['args']['data'])[0]['pk'], pk)
        await communicator.disconnect()

    async def test_connect_fails(self):
        communicator = AuthWebsocketCommunicator(application, "/sdc_ws/model/Author", user=self.user)
        connected, subprotocol = await communicator.connect()
        self.assertTrue(connected)
        await communicator.send_json_to({
            "event": 'model',
            "event_type": 'None',
            "event_id": 'id',
            "args": {
                "model_name": "Author",
                "model_query": {}
            }
        })
        message = await communicator.receive_from()
        self.assertTrue(json.loads(message)["is_error"])

    async def test_load(self):
        communicator = AuthWebsocketCommunicator(application, "/sdc_ws/model/Author", user=self.user)
        connected, subprotocol = await communicator.connect()
        self.assertTrue(connected)
        await communicator.send_json_to({
            "event": 'model',
            "event_type": 'load',
            "event_id": 'id',
            "args": {
                "model_name": "Author",
                "model_query": {}
            }
        })
        message = json.loads(await communicator.receive_from())
        self.assertListEqual([x['fields']['name'] for x in json.loads(message['args']['data'])],
                             ['Martin', 'Nina', 'Artin'])
        self.assertListEqual(list(message.keys()), ['type', 'event_id', 'args', 'is_error'])

    async def test_load_with_limit(self):
        communicator = AuthWebsocketCommunicator(application, "/sdc_ws/model/Author", user=self.user)
        connected, subprotocol = await communicator.connect()
        self.assertTrue(connected)
        for event_id, limit in (('two', 2), ('bad', 0)):
            await communicator.send_json_to({
                "event": 'model',
                "event_type": 'load',
                "event_id": event_id,
                "args": {"model_name": "Author", "model_query": {}, "limit": limit}
            })
            message = json.loads(await communicator.receive_from())
            if event_id == 'two':
                # The server slices the query: only the first rows are sent
                self.assertListEqual([x['fields']['name'] for x in json.loads(message['args']['data'])],
                                     ['Martin', 'Nina'])
            else:
                self.assertTrue(message['is_error'])
        await communicator.disconnect()

    async def test_edit_form(self):
        communicator = AuthWebsocketCommunicator(application, "/sdc_ws/model/Author", user=self.user)
        connected, subprotocol = await communicator.connect()
        self.assertTrue(connected)
        await communicator.send_json_to({
            "event": 'model',
            "event_type": 'edit_form',
            "event_id": 'id',
            "args": {
                "model_name": "Author",
                "pk": 1,
                "model_query": {}
            }
        })
        message = json.loads(await communicator.receive_from())
        self.assertTrue('html' in message)
        self.assertListEqual(list(message.keys()), ['type', 'event_id', 'html', 'is_error'])

    async def test_create_form(self):
        communicator = AuthWebsocketCommunicator(application, "/sdc_ws/model/Author", user=self.user)
        connected, subprotocol = await communicator.connect()
        self.assertTrue(connected)
        await communicator.send_json_to({
            "event": 'model',
            "event_type": 'create_form',
            "event_id": 'id',
            "args": {
                "model_name": "Author",
                "model_query": {}
            }
        })
        message = json.loads(await communicator.receive_from())
        self.assertTrue('html' in message)
        self.assertListEqual(list(message.keys()), ['type', 'event_id', 'html', 'is_error'])

    async def test_list_view(self):
        communicator = AuthWebsocketCommunicator(application, "/sdc_ws/model/Author", user=self.user)
        connected, subprotocol = await communicator.connect()
        self.assertTrue(connected)
        await communicator.send_json_to({
            "event": 'model',
            "event_type": 'list_view',
            "event_id": 'id',
            "args": {
                "model_name": "Author",
                "model_query": {}
            }
        })
        message = json.loads(await communicator.receive_from())
        self.assertTrue('html' in message)
        self.assertListEqual(list(message.keys()), ['type', 'event_id', 'html', 'args', 'is_error'])

    async def test_detail_view(self):
        communicator = AuthWebsocketCommunicator(application, "/sdc_ws/model/Author", user=self.user)
        connected, subprotocol = await communicator.connect()
        self.assertTrue(connected)
        await communicator.send_json_to({
            "event": 'model',
            "event_type": 'detail_view',
            "event_id": 'id',
            "args": {
                "model_name": "Author",
                "pk": 1,
                "model_query": {}
            }
        })
        message = json.loads(await communicator.receive_from())
        self.assertTrue('html' in message)
        self.assertListEqual(list(message.keys()), ['type', 'event_id', 'html', 'args', 'is_error'])

    async def test_create(self):
        communicator = AuthWebsocketCommunicator(application, "/sdc_ws/model/Author", user=self.user)
        connected, subprotocol = await communicator.connect()
        self.assertTrue(connected)

        new_autor_data = {
            "name": "New Author",
            "age": 33
        }

        await communicator.send_json_to({
            "event": 'model',
            "event_type": 'create',
            "event_id": 'id',
            "args": {
                "model_name": "Author",
                "data": new_autor_data,
                "model_query": {}
            }
        })
        message = json.loads(await communicator.receive_from())
        instance = json.loads(message['data']['instance'])[0]
        self.assertEqual(instance['pk'], 4)
        self.assertDictEqual(instance['fields'], new_autor_data)
        self.assertListEqual(list(message.keys()), ['header', 'msg', 'type', 'event_id', 'data', 'html', 'is_error'])

    async def test_save(self):
        communicator = AuthWebsocketCommunicator(application, "/sdc_ws/model/Author", user=self.user)
        connected, subprotocol = await communicator.connect()
        self.assertTrue(connected)

        new_autor_data = {
            "name": "Martin",
            "pk": 1,
            "age": 50
        }

        await communicator.send_json_to({
            "event": 'model',
            "event_type": 'save',
            "event_id": 'id',
            "args": {
                "model_name": "Author",
                "data": new_autor_data,
                "pk": 1,
                "model_query": {}
            }
        })
        message = json.loads(await communicator.receive_from())
        instance = json.loads(message['data']['instance'])[0]
        del new_autor_data['pk']
        self.assertEqual(instance['pk'], 1)
        self.assertDictEqual(instance['fields'], new_autor_data)
        self.assertListEqual(list(message.keys()), ['header', 'msg', 'type', 'event_id', 'data', 'html', 'is_error'])

    async def test_delete(self):
        communicator = AuthWebsocketCommunicator(application, "/sdc_ws/model/Author", user=self.user)
        connected, subprotocol = await communicator.connect()
        self.assertTrue(connected)
        await communicator.send_json_to({
            "event": 'model',
            "event_type": 'delete',
            "event_id": 'id',
            "args": {
                "model_name": "Author",
                "pk": 1,
                "model_query": {}
            }
        })
        message = json.loads(await communicator.receive_from())
        self.assertListEqual(list(message.keys()), ['type', 'event_id', 'is_error'])
        self.assertFalse(message['is_error'])

        await communicator.send_json_to({
            "event": 'model',
            "event_type": 'delete',
            "event_id": 'id',
            "args": {
                "model_name": "Author",
                "pk": 1,
                "model_query": {}
            }
        })
        message = json.loads(await communicator.receive_from())
        self.assertListEqual(list(message.keys()), ['type', 'is_error', 'msg', 'event_id', 'header'])
        self.assertTrue(message['is_error'])

    async def test_not_allowd(self):
        communicator = AuthWebsocketCommunicator(application, "/sdc_ws/model/BookContent")
        connected, subprotocol = await communicator.connect()
        self.assertTrue(connected)

        await communicator.send_json_to({
            "event": 'model',
            "event_type": 'load',
            "event_id": 'idxx',
            "args": {
                "model_name": "BookContent",
                "pk": 1,
                "model_query": {}
            }
        })
        message = json.loads(await communicator.receive_from())
        self.assertEqual(message['msg'], '403 Not allowed!')
        self.assertListEqual(list(message.keys()), ['type', 'is_error', 'msg', 'event_id', 'header'])


    @override_settings(MEDIA_ROOT = settings.BASE_DIR / 'test_media')
    async def test_upload(self):
        file = settings.BASE_DIR / 'test_media/TEST_FILE.txt'
        if os.path.exists(file):
            os.remove(file)
        communicator = AuthWebsocketCommunicator(application, "/sdc_ws/model/BookContent", user=self.user)
        connected, subprotocol = await communicator.connect()
        self.assertTrue(connected)
        file_content = ["I am a long", " long file"]
        key = "text"
        file_name = "TEST_FILE.txt"
        id = "upload_TEST_FILE.txt"
        file_size = len(file_content[0]) + len(file_content[1])
        files = {
            key: {
                'id': id,
                'file_name': file_name,
                'field_name': key,
                'content_length': file_size,
            }
        }

        for i in range(len(file_content)):
            await communicator.send_json_to({
                "event": 'model',
                "event_type": 'upload',
                "event_id": id,
                "args": {
                    "chunk": file_content[i],
                    "idx": i,
                    "number_of_chunks": 2,
                    "file_name": file_name,
                    "field_name": key,
                    "content_length": file_size,
                    "content_type": "text",
                    "model_name": 'BookContent',
                    "model_query": {}
                }
            })
        message = json.loads(await communicator.receive_from())
        self.assertFalse(message['is_error'])
        await communicator.send_json_to({
            "event": 'model',
            "event_type": 'create',
            "event_id": 'id',
            "args": {
                "model_name": "BookContent",
                "data": {'user': self.user.pk},
                "files": files,
                "model_query": {}
            }
        })
        message = json.loads(await communicator.receive_from())
        self.assertListEqual(list(message.keys()), ['header', 'msg', 'type', 'event_id', 'data', 'html', 'is_error'])
        self.assertTrue('media/TEST_FILE' in json.loads(message['data']['instance'])[0]['fields']['text']['url'])
        with open(settings.BASE_DIR / 'test_media/TEST_FILE.txt', 'r') as f:
            self.assertEqual(f.read(), ''.join(file_content))
        os.remove(settings.BASE_DIR / 'test_media/TEST_FILE.txt')


class OpenApiHttpApiTest(TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        openapi_path = Path(settings.BASE_DIR) / "openapi.generated.yaml"

        # safe_load: the file must not contain Python-specific YAML tags.
        with open(openapi_path, "r") as f:
            cls.openapi = yaml.safe_load(f)

    def setUp(self):
        self.password = "api-test-password"
        self.user = User.objects.create_user(username="api-user", password=self.password)
        self.other_user = User.objects.create_user(username="other-api-user", password=self.password)

        self.martin = Author.objects.create(name="Martin", age=22)
        self.nina = Author.objects.create(name="Nina", age=23)
        self.book = Book.objects.create(title="My super Book", author=self.martin)
        Book.objects.create(title="The black story", author=self.nina)

        self.media_root = tempfile.TemporaryDirectory()
        self.settings_override = override_settings(MEDIA_ROOT=self.media_root.name)
        self.settings_override.enable()
        self.addCleanup(self.settings_override.disable)
        self.addCleanup(self.media_root.cleanup)

        self.book_content = BookContent.objects.create(
            user=self.user,
            text=ContentFile("mine", name="api_mine.txt"),
        )
        BookContent.objects.create(
            user=self.other_user,
            text=ContentFile("other", name="api_other.txt"),
        )

        login_data = self.login()
        self.access_token = login_data["access_token"]

    def login(self):
        response = self.client.post(
            "/sdc_api/login/",
            data=json.dumps({"username": self.user.username, "password": self.password}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        return response.json()

    def assert_documented_response(self, path, method, status_code):
        operation = self.openapi["paths"][path][method]
        self.assertIn(str(status_code), operation["responses"])

    def assert_openapi_schema_fields(self, schema_name, actual_fields):
        schemas = self.openapi["components"]["schemas"]
        self.assertEqual(set(schemas[schema_name]["properties"]), {"model", "pk", "fields"})
        self.assertEqual(set(schemas[f"{schema_name}Fields"]["properties"]), set(actual_fields) - {"id"})

    def auth_headers(self, token=None):
        return {"HTTP_AUTHORIZATION": f"Bearer {token or self.access_token}"}

    def api_url(self, model_name, pk=None):
        if pk is None:
            return f"/sdc_api/{model_name}/"
        return f"/sdc_api/{model_name}/{pk}/"

    def form_body(self, data):
        return urlencode(data)

    def flatten_sdc_instance(self, data):
        return {"id": data["pk"], **data["fields"]}

    def test_login_and_refresh_tokens_match_openapi_description(self):
        self.assert_documented_response("/sdc_api/login/", "post", 200)
        self.assert_documented_response("/sdc_api/login/", "get", 200)
        self.assert_documented_response("/sdc_api/login/", "get", 410)
        self.assert_documented_response("/sdc_api/login/", "post", 401)

        token_fields = self.openapi["paths"]["/sdc_api/login/"]["post"]["responses"]["200"][
            "content"
        ]["application/json"]["schema"]["properties"]
        self.assertEqual(set(token_fields), {"access_token", "token_type", "token_id", "expires_at", "privileges"})

        login_data = self.login()
        self.assertEqual(set(login_data), set(token_fields))
        self.assertEqual(login_data["token_type"], "bearer")

        # Login tokens are not refreshed (only refresh JWTs of SDC <= 0.162 are): log in again instead
        refresh_response = self.client.get(
            "/sdc_api/login/",
            **self.auth_headers(login_data["access_token"]),
        )
        self.assertEqual(refresh_response.status_code, 410)

        invalid_response = self.client.post(
            "/sdc_api/login/",
            data=json.dumps({"username": self.user.username, "password": "wrong"}),
            content_type="application/json",
        )
        self.assertEqual(invalid_response.status_code, 401)

    def test_model_endpoints_require_bearer_token(self):
        self.assertEqual(self.openapi["security"], [{"BearerAuth": []}])
        response = self.client.get(self.api_url("Author"))
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json(), {"error": "Missing Authorization header"})

    def test_author_list_detail_create_replace_and_patch(self):
        self.assert_documented_response("/sdc_api/author/", "get", 200)
        self.assert_documented_response("/sdc_api/author/{id}/", "get", 200)
        self.assert_documented_response("/sdc_api/author/{id}/", "put", 200)
        self.assert_documented_response("/sdc_api/author/{id}/", "patch", 200)

        list_response = self.client.get(self.api_url("Author"), **self.auth_headers())
        self.assertEqual(list_response.status_code, 200)
        list_data = list_response.json()
        self.assertTrue(list_data["success"])
        self.assertEqual(
            [self.flatten_sdc_instance(item)["name"] for item in list_data["data"]],
            ["Martin", "Nina"],
        )
        self.assert_openapi_schema_fields("Author", self.flatten_sdc_instance(list_data["data"][0]).keys())

        detail_response = self.client.get(self.api_url("Author", self.martin.pk), **self.auth_headers())
        self.assertEqual(detail_response.status_code, 200)
        detail_data = self.flatten_sdc_instance(detail_response.json()["data"])
        self.assertEqual(detail_data, {"id": self.martin.pk, "name": "Martin", "age": 22})

        create_response = self.client.post(
            self.api_url("Author"),
            data={"name": "Ada", "age": 36},
            **self.auth_headers(),
        )
        self.assertEqual(create_response.status_code, 200)
        created_author = Author.objects.get(name="Ada")
        create_data = create_response.json()
        self.assertTrue(create_data["success"])
        self.assertEqual(self.flatten_sdc_instance(create_data["data"]),
                         {"id": created_author.pk, "name": "Ada", "age": 36})

        replace_response = self.client.put(
            self.api_url("Author", created_author.pk),
            data=self.form_body({"name": "Ada Lovelace", "age": 37}),
            content_type="application/x-www-form-urlencoded",
            **self.auth_headers(),
        )
        self.assertEqual(replace_response.status_code, 200)
        self.assertEqual(
            self.flatten_sdc_instance(replace_response.json()["data"]),
            {"id": created_author.pk, "name": "Ada Lovelace", "age": 37},
        )

        patch_response = self.client.patch(
            self.api_url("Author", created_author.pk),
            data=self.form_body({"age": 38}),
            content_type="application/x-www-form-urlencoded",
            **self.auth_headers(),
        )
        self.assertEqual(patch_response.status_code, 200)
        self.assertEqual(
            self.flatten_sdc_instance(patch_response.json()["data"]),
            {"id": created_author.pk, "name": "Ada Lovelace", "age": 38},
        )

    def test_write_operations_are_documented(self):
        self.assert_documented_response("/sdc_api/author/", "post", 200)
        self.assert_documented_response("/sdc_api/author/", "post", 400)
        self.assert_documented_response("/sdc_api/author/{id}/", "delete", 200)
        put = self.openapi["paths"]["/sdc_api/author/{id}/"]["put"]["requestBody"]["content"]
        self.assertIn("application/json", put)
        file_put = self.openapi["paths"]["/sdc_api/bookcontent/{id}/"]["put"]["requestBody"]["content"]
        self.assertEqual(list(file_put), ["multipart/form-data"])
        user_fields = self.openapi["components"]["schemas"]["SdcUserFields"]["properties"]
        self.assertNotIn("password", user_fields)
        self.assertEqual(user_fields["last_login"]["format"], "date-time")

    def test_json_bodies_and_missing_ids(self):
        created = self.client.post(self.api_url("Author"), data=json.dumps({"name": "Ada", "age": 36}),
                                   content_type="application/json", **self.auth_headers())
        self.assertEqual(created.status_code, 200)
        pk = created.json()["data"]["pk"]

        patched = self.client.patch(self.api_url("Author", pk), data=json.dumps({"age": 37}),
                                    content_type="application/json", **self.auth_headers())
        self.assertEqual(patched.status_code, 200)
        self.assertEqual(self.flatten_sdc_instance(patched.json()["data"]), {"id": pk, "name": "Ada", "age": 37})

        invalid = self.client.post(self.api_url("Author"), data="[1]", content_type="application/json",
                                   **self.auth_headers())
        self.assertEqual(invalid.status_code, 400)

        for method in ("put", "patch", "delete"):
            response = getattr(self.client, method)(self.api_url("Author"), **self.auth_headers())
            self.assertEqual(response.status_code, 405, method)
        self.assertEqual(self.client.post(self.api_url("Author", pk), **self.auth_headers()).status_code, 405)

    def test_multipart_put_uploads_a_file(self):
        from django.test.client import encode_multipart, BOUNDARY, MULTIPART_CONTENT
        body = encode_multipart(BOUNDARY, {
            "user": str(self.user.pk),
            "text": ContentFile(b"new content", name="api_new.txt"),
        })
        response = self.client.put(self.api_url("BookContent", self.book_content.pk), data=body,
                                   content_type=MULTIPART_CONTENT, **self.auth_headers())
        self.assertEqual(response.status_code, 200)
        self.book_content.refresh_from_db()
        self.assertTrue(self.book_content.text.name.endswith(".txt"))
        self.assertIn("api_new", self.book_content.text.name)

    def test_delete(self):
        other_content = BookContent.objects.get(user=self.other_user)
        forbidden = self.client.delete(self.api_url("BookContent", other_content.pk), **self.auth_headers())
        self.assertEqual(forbidden.status_code, 404)
        self.assertTrue(BookContent.objects.filter(pk=other_content.pk).exists())

        response = self.client.delete(self.api_url("BookContent", self.book_content.pk), **self.auth_headers())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"success": True})
        self.assertFalse(BookContent.objects.filter(pk=self.book_content.pk).exists())

    def test_book_list_and_detail_match_openapi_description(self):
        self.assert_documented_response("/sdc_api/book/", "get", 200)
        self.assert_documented_response("/sdc_api/book/{id}/", "get", 200)

        list_response = self.client.get(self.api_url("Book"), **self.auth_headers())
        self.assertEqual(list_response.status_code, 200)
        list_data = list_response.json()
        self.assertTrue(list_data["success"])
        self.assertEqual(
            [self.flatten_sdc_instance(item)["title"] for item in list_data["data"]],
            ["My super Book", "The black story"],
        )
        self.assert_openapi_schema_fields("Book", self.flatten_sdc_instance(list_data["data"][0]).keys())

        detail_response = self.client.get(self.api_url("Book", self.book.pk), **self.auth_headers())
        self.assertEqual(detail_response.status_code, 200)
        detail_data = self.flatten_sdc_instance(detail_response.json()["data"])
        self.assertEqual(
            detail_data,
            {"id": self.book.pk, "title": "My super Book", "author": self.martin.pk},
        )

    def test_book_content_is_authenticated_and_scoped_to_current_user(self):
        self.assert_documented_response("/sdc_api/bookcontent/", "get", 200)
        self.assert_documented_response("/sdc_api/bookcontent/{id}/", "get", 200)

        list_response = self.client.get(self.api_url("BookContent"), **self.auth_headers())
        self.assertEqual(list_response.status_code, 200)
        list_data = list_response.json()
        self.assertTrue(list_data["success"])
        self.assertEqual(len(list_data["data"]), 1)

        content_data = self.flatten_sdc_instance(list_data["data"][0])
        self.assert_openapi_schema_fields("BookContent", content_data.keys())
        self.assertEqual(content_data["id"], self.book_content.pk)
        self.assertEqual(content_data["user"], self.user.pk)
        self.assertEqual(content_data["text"]["name"], "api_mine.txt")

        detail_response = self.client.get(self.api_url("BookContent", self.book_content.pk), **self.auth_headers())
        self.assertEqual(detail_response.status_code, 200)
        self.assertEqual(self.flatten_sdc_instance(detail_response.json()["data"])["id"], self.book_content.pk)

        other_content = BookContent.objects.get(user=self.other_user)
        forbidden_detail = self.client.get(self.api_url("BookContent", other_content.pk), **self.auth_headers())
        self.assertEqual(forbidden_detail.status_code, 404)


class SecurityDefaultsTest(TestCase):
    """Regression tests for field filtering, SdcUser defaults and JWT checks."""

    def setUp(self):
        self.password = "security-test-password"
        self.user = User.objects.create_user(username="sec-user", password=self.password)
        self.other_user = User.objects.create_user(username="sec-other", password=self.password)
        self.admin = User.objects.create_superuser(username="sec-admin", password=self.password)

    def serialize(self, obj):
        from sdc_core.sdc_extentions.models import SDCSerializer
        return json.loads(SDCSerializer().serialize([obj]))[0]

    def test_filter_model_fields_applies_to_model_fields(self):
        from sdc_core.sdc_extentions.models import filter_model_fields

        class Obj:
            class SdcMeta:
                fields = '__all__'
                exclude = ['secret']

        self.assertEqual(filter_model_fields(Obj, {'a': 1, 'secret': 2}), {'a': 1})
        Obj.SdcMeta.fields, Obj.SdcMeta.exclude = ['a'], None
        self.assertEqual(filter_model_fields(Obj, {'a': 1, 'secret': 2}), {'a': 1})
        Obj.SdcMeta.fields, Obj.SdcMeta.exclude = ['a'], ['secret']
        with self.assertRaises(Exception):
            filter_model_fields(Obj, {'a': 1})

    def test_serializer_keeps_structure_and_hides_password(self):
        data = self.serialize(self.user)
        self.assertEqual(set(data.keys()), {'model', 'pk', 'fields'})
        self.assertEqual(data['pk'], self.user.pk)
        self.assertIn('username', data['fields'])
        self.assertNotIn('password', data['fields'])

    def test_password_is_not_filterable(self):
        from django.core.exceptions import PermissionDenied
        from sdc_core.sdc_extentions.models import sanitize_filter_query
        with self.assertRaises(PermissionDenied):
            sanitize_filter_query(User, {'password__startswith': 'pbkdf2'})

    def test_default_sdc_user_authorisation(self):
        from django.contrib.auth.models import AnonymousUser
        anonymous = AnonymousUser()
        for action in ('connect', 'create_form', 'create'):
            self.assertTrue(User.is_authorised(anonymous, action, {}), action)
        for action in ('load', 'list_view', 'save', 'edit_form', 'delete', 'upload'):
            self.assertFalse(User.is_authorised(anonymous, action, {}), action)
        for action in ('load', 'save', 'edit_form', 'named_form'):
            self.assertTrue(User.is_authorised(self.user, action, {}), action)
        for action in ('delete', 'upload'):
            self.assertFalse(User.is_authorised(self.user, action, {}), action)
            self.assertTrue(User.is_authorised(self.admin, action, {}), action)
        self.assertEqual(list(User.get_queryset(self.user, 'load', {})), [self.user])

    def test_inactive_user_token_is_rejected(self):
        login = {"data": json.dumps({"username": self.user.username, "password": self.password}),
                 "content_type": "application/json"}
        response = self.client.post("/sdc_api/login/", **login)
        self.assertEqual(response.status_code, 200)
        tokens = response.json()
        headers = {"HTTP_AUTHORIZATION": f"Bearer {tokens['access_token']}"}
        self.assertEqual(self.client.get("/sdc_api/SdcUser/", **headers).status_code, 200)

        self.user.is_active = False
        self.user.save()
        self.assertEqual(self.client.get("/sdc_api/SdcUser/", **headers).status_code, 401)
        # An inactive user cannot log in again either
        self.assertEqual(self.client.post("/sdc_api/login/", **login).status_code, 401)


class ServerRuntimeTest(TestCase):
    """Regression tests for the model consumer, search helpers and decorators."""

    def setUp(self):
        self.user = User.objects.create_user(username='runtime-user', password='pw')
        self.martin = Author.objects.create(name='Martin', age=22)
        self.nina = Author.objects.create(name='Nina', age=23)

    async def open(self, path="/sdc_ws/model/Author"):
        communicator = AuthWebsocketCommunicator(application, path, user=self.user)
        connected, _ = await communicator.connect()
        self.assertTrue(connected)
        return communicator

    async def request(self, communicator, event_type, **args):
        args.setdefault('model_name', 'Author')
        await communicator.send_json_to({"event": 'model', "event_type": event_type,
                                         "event_id": event_type, "args": args})
        return json.loads(await communicator.receive_from())

    async def test_live_updates_survive_form_requests(self):
        communicator = await self.open()
        await self.request(communicator, 'connect', model_query={'age': 22})
        await self.request(communicator, 'load', model_query={'age': 22})
        # A form request sends no filter; it must not change what is forwarded.
        form = await self.request(communicator, 'edit_form', model_query={}, pk=self.martin.pk)
        self.assertFalse(form['is_error'])

        def rename():
            self.martin.name = 'Martin S.'
            self.martin.save()
        await _write_and_notify(rename)
        message = json.loads(await communicator.receive_from())
        self.assertEqual((message['type'], message['pk']), ('on_update', self.martin.pk))

        # on_create follows the filter of the last full load (age 22), not of the form request.
        await _write_and_notify(Author.objects.create, name='Other', age=50)
        self.assertTrue(await communicator.receive_nothing(timeout=0.3))
        created = await _write_and_notify(Author.objects.create, name='Twin', age=22)
        message = json.loads(await communicator.receive_from())
        self.assertEqual((message['type'], message['pk']), ('on_create', created.pk))
        await communicator.disconnect()

    async def test_data_load_gets_queryset_and_clean_query(self):
        from unittest import mock
        calls = []

        def data_load(user, queryset, model_query):
            calls.append((user, set(queryset.values_list('pk', flat=True)), model_query))
            return queryset.filter(name='Nina')

        with mock.patch.object(Author, 'data_load', side_effect=data_load):
            communicator = await self.open()
            await self.request(communicator, 'connect', model_query={})
            loaded = await self.request(communicator, 'load', model_query={'age__gte': 1})
            await communicator.disconnect()
        self.assertEqual([x['pk'] for x in json.loads(loaded['args']['data'])], [self.nina.pk])
        self.assertEqual(calls[-1][0], self.user)
        self.assertEqual(calls[-1][2], {'age__gte': 1})

    async def test_model_id_route_restricts_the_connection(self):
        communicator = await self.open(f"/sdc_ws/model/Author/{self.nina.pk}")
        await self.request(communicator, 'connect', model_query={})
        loaded = await self.request(communicator, 'load', model_query={})
        await communicator.disconnect()
        self.assertEqual([x['pk'] for x in json.loads(loaded['args']['data'])], [self.nina.pk])

    async def test_form_class_in_sdc_meta_renders(self):
        from unittest import mock
        from main_test.forms import AuthorForm
        with mock.patch.object(Author.SdcMeta, 'edit_form', AuthorForm):
            communicator = await self.open()
            await self.request(communicator, 'connect', model_query={})
            form = await self.request(communicator, 'edit_form', model_query={}, pk=self.martin.pk)
            await communicator.disconnect()
        self.assertFalse(form['is_error'])
        self.assertIn('name="name"', form['html'])

    async def test_on_disconnected_is_called(self):
        from unittest import mock
        seen = []
        with mock.patch.object(Author.SdcMeta, 'on_disconnected', staticmethod(lambda qs: seen.append(list(qs))),
                               create=True):
            communicator = await self.open()
            await self.request(communicator, 'connect', model_query={'age': 23})
            await communicator.disconnect()
        self.assertEqual(seen, [[self.nina]])

    def test_case_insensitive_model_lookup(self):
        from sdc_core.sdc_extentions.models import CaseInsensitiveDict
        first = CaseInsensitiveDict({'Book': 1})
        second = CaseInsensitiveDict({'Author': 2})
        self.assertEqual(first['BOOK'], 1)
        self.assertIn('book', first)
        self.assertNotIn('author', first)
        self.assertEqual(second.get('aUtHoR'), 2)

    def test_search_form_edge_cases(self):
        from main_test.models import AuthorSearchForm
        qs = Author.objects.all()
        # Partial values (no _method) are valid; empty order_by falls back to the default.
        result = handle_search_form(qs, AuthorSearchForm(data={'search': 'Nin', 'order_by': ''}))
        self.assertEqual(list(result['instances']), [self.nina])
        self.assertEqual(len(handle_search_form(qs, AuthorSearchForm(data=None))['instances']), 2)

        class EmptyMeansNothing(AuthorSearchForm):
            NO_RESULTS_ON_EMPTY_SEARCH = True

        result = handle_search_form(qs, EmptyMeansNothing(data={}), range=2)
        self.assertEqual(list(result['instances']), [])
        self.assertEqual(result['total_count'], 0)

    def test_channel_login_on_methods(self):
        import asyncio
        from types import SimpleNamespace
        from django.contrib.auth.models import AnonymousUser
        from django.core.exceptions import PermissionDenied
        from sdc_core.sdc_extentions.views import channel_login

        class View:
            @channel_login
            def call(self, channel, value=None):
                return value

            @channel_login
            async def acall(self, channel, value=None):
                return value

        request = SimpleNamespace(user=self.user)
        consumer = SimpleNamespace(scope={'user': self.user})
        self.assertEqual(View().call(request, value=1), 1)
        self.assertEqual(asyncio.run(View().acall(consumer, value=2)), 2)
        with self.assertRaises(PermissionDenied):
            View().call(SimpleNamespace(user=AnonymousUser()))

    def test_searchable_select_renders_attrs(self):
        from sdc_tools.widgets import SearchableSelect
        html = SearchableSelect(attrs={'data-extra': 'x'}).render('author', None)
        self.assertIn('class="searchable-select"', html)
        self.assertIn('data-extra="x"', html)


@override_settings(HOME_URL='https://example.com', DEFAULT_FROM_EMAIL='noreply@example.com')
class SdcUserWebsocketFlowTest(TransactionTestCase):
    """sdc_user server calls over the WebSocket.

    A TransactionTestCase: every call runs in its own thread with its own database
    connection, so it cannot write while a TestCase holds the test transaction open.
    """

    def setUp(self):
        from django.core import mail
        self.mail = mail
        self.user = User.objects.create_user(username='flow-user', password='old-Pass-123', email='a@example.com')
        mail.outbox = []

    async def test_server_calls_work_over_websocket(self):
        async def call(function, **args):
            communicator = AuthWebsocketCommunicator(application, "/sdc_ws/ws/", user=self.user)
            await communicator.connect()
            await communicator.send_json_to({"event": "sdc_call", "id": "1", "app": "sdc_user",
                                             "controller": function[0], "function": function[1], "args": args})
            message = json.loads(await communicator.receive_from())
            await communicator.disconnect()
            return message

        user_id = await call(('sdc-user', 'get_user_id'))
        self.assertEqual((user_id['type'], user_id['data']), ('sdc_recall', self.user.pk))
        sent = await call(('sdc-password-forgotten', 'send_email'), mail='flow-user')
        self.assertEqual(sent['type'], 'sdc_recall')
        self.assertIn('msg', sent['data'])
        self.assertEqual(len(self.mail.outbox), 1)
        missing = await call(('sdc-password-forgotten', 'send_email'), mail='nobody')
        self.assertTrue(missing['is_error'])
        self.assertEqual(missing['msg'], 'User not found')


class SdcUserFlowTest(TestCase):
    """Regression tests for sdc_user: e-mails, login check, server calls, password change."""

    def setUp(self):
        from django.core import mail
        self.mail = mail
        self.user = User.objects.create_user(username='flow-user', password='old-Pass-123', email='a@example.com')
        mail.outbox = []

    def test_confirmation_mail_is_sent_once_per_change(self):
        self.user.email = 'b@example.com'
        self.user.save()
        self.user.save()
        self.assertEqual(len(self.mail.outbox), 1)
        self.assertEqual(self.mail.outbox[0].to, ['b@example.com'])

    def test_mail_errors_are_logged_not_raised(self):
        from unittest import mock
        from sdc_user.mails import send_email_reset_email
        with mock.patch('django.core.mail.EmailMessage.send', side_effect=OSError('smtp down')), \
                self.assertLogs('sdc_user.mails', level='ERROR'):
            self.user.email = 'c@example.com'
            self.user.save()
            self.assertFalse(send_email_reset_email(self.user))
        self.assertEqual(User.objects.get(pk=self.user.pk).email, 'c@example.com')

    def login(self):
        from django.urls import reverse
        return self.client.post(reverse('scd_view_sdc_login'), data={
            '_method': 'api', 'username': 'flow-user', 'password': 'old-Pass-123'})

    def test_confirmed_email_is_only_required_when_enabled(self):
        self.assertEqual(self.login().status_code, 301)
        self.client.logout()
        with override_settings(SDC_USER_REQUIRE_CONFIRMED_EMAIL=True):
            response = self.login()
            self.assertEqual(response.status_code, 400)
            self.assertEqual(len(self.mail.outbox), 1)
            self.user.email_confirmed = True
            self.user.save()
            self.assertEqual(self.login().status_code, 301)

    def test_password_change_keeps_the_current_session(self):
        from django.contrib.auth import HASH_SESSION_KEY, SESSION_KEY
        from django.contrib.sessions.backends.db import SessionStore
        from sdc_user.forms import SdcUserPassword
        session = SessionStore()
        session[SESSION_KEY] = str(self.user.pk)
        session[HASH_SESSION_KEY] = self.user.get_session_auth_hash()
        session.save()
        self.user.scope = {'session': session}

        form = SdcUserPassword(instance=self.user, data={
            'password_old': 'old-Pass-123', 'password1': 'new-Pass-456!x', 'password2': 'new-Pass-456!x'})
        self.assertTrue(form.is_valid(), form.errors)
        form.save()
        self.assertEqual(SessionStore(session.session_key)[HASH_SESSION_KEY], self.user.get_session_auth_hash())

    def test_server_calls_over_http_support_async_methods(self):
        from django.urls import reverse
        self.client.force_login(self.user)
        for name in ('call_echo', 'call_async_echo'):
            response = self.client.post(reverse('scd_view_main_view'), data={
                '_method': 'sdc_server_call', '_sdc_func_name': name, 'data': json.dumps({'a': 1})})
            self.assertEqual(response.status_code, 200, name)
            self.assertEqual(response.json()['_return_data'], {'a': 1}, name)


class DbToolsTest(TestCase):
    """Regression tests for sdc_db_tools and sdc_shell_execute_script."""

    def test_backup_and_restore_round_trip(self):
        from django.contrib.admin.models import LogEntry, ADDITION
        from django.contrib.contenttypes.models import ContentType
        from django.core.management import call_command
        admin = User.objects.create_superuser('db-admin', password='pw')
        author = Author.objects.create(name='Restored', age=40)
        Book.objects.create(title='Restored book', author=author)
        LogEntry.objects.create(user=admin, content_type=ContentType.objects.get_for_model(Author),
                                object_id=str(author.pk), object_repr='Restored', action_flag=ADDITION)

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'backup'
            call_command('sdc_db_tools', '-b', '-p', str(path))
            self.assertFalse((path / 'contenttypes__ContentType.json').exists())
            LogEntry.objects.all().delete()
            Book.objects.all().delete()
            Author.objects.all().delete()
            # Files are loaded in name order (Book before Author); loaddata resolves the references.
            call_command('sdc_db_tools', '-r', '-p', str(path))

        book = Book.objects.get(title='Restored book')
        self.assertEqual(book.author.name, 'Restored')
        self.assertEqual(LogEntry.objects.get().content_type.model_class(), Author)

    def test_restore_errors_are_reported(self):
        from django.core.management import call_command, CommandError
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(CommandError):
                call_command('sdc_db_tools', '-r', '-p', str(Path(tmp) / 'missing'))
            with self.assertRaises(CommandError):
                call_command('sdc_db_tools', '-r', '-p', tmp)
        with self.assertRaises(CommandError):
            call_command('sdc_db_tools')

    def test_clear_drops_the_tables(self):
        from unittest import mock
        from django.core.management import call_command
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch('sdc_core.management.commands.sdc_db_tools.drop_all_tables') as drop:
            call_command('sdc_db_tools', '-c', '-p', str(Path(tmp) / 'backup'))
        drop.assert_called_once_with()

    def test_shell_execute_script_requires_a_script(self):
        from django.core.management import call_command, CommandError
        with self.assertRaises(CommandError):
            call_command('sdc_shell_execute_script')

    def test_register_test_user_checks_the_login(self):
        import io
        from contextlib import redirect_stdout
        from sdc_core.sdc_extentions.test_utils import register_test_user
        User.objects.create_user('seed-user', password='right')
        with self.assertRaises(RuntimeError):
            register_test_user('seed-user', 'wrong')
        out = io.StringIO()
        with redirect_stdout(out):
            register_test_user('seed-user', 'right')
        self.assertRegex(out.getvalue(), r'^USER_FOR_SDC_TESTS\$\$\$seed-user\$\$\$\w+\n$')
