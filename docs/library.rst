First App
=========

We want to create a library app.
A library has books that can be borrowed online. However, each book can only be borrowed once.

By the end you will have touched every core part of SDC: controllers, DOM events,
server calls, live-syncing models, forms, navigation, and permissions.

.. note::

   **Prerequisites:** Python ≥ 3.13, Django ≥ 6.0, Node ≥ 18, and basic familiarity
   with Django (apps, models, migrations). You do **not** need a frontend framework —
   SDC *is* the frontend.

The one idea to hold onto
-------------------------

**Every UI piece in SDC is a pair:** a server-side ``SDCView`` (renders an HTML
fragment, runs permissions, exposes callable methods) and a client-side
``AbstractSDC`` controller (loads that fragment, binds events, manages children,
talks back to the server). They share a name and are joined by a **custom HTML
tag**::

    controller "catalog"  ─►  server class Catalog(SDCView)   (renders the fragment)
                          ─►  client class CatalogController   (drives the DOM)
                          ─►  used in markup as  <catalog></catalog>

The CLI generates both halves for you and keeps URLs and the JS build in sync.
You mostly fill in behavior. The naming map is fixed:

- controller name is ``snake_case`` (``my_list``)
- → JS class ``MyListController`` → server class ``MyList``
- → HTML tag ``<my-list>`` → ``contentUrl = "/sdc_view/main_app/my_list"``

Project setup
-------------

First we need to create a new project. Therefore, cd into the development directory.

.. code-block:: sh

    PROJECT_NAME=Library
    pip install django
    django-admin startproject $PROJECT_NAME
    cd ./$PROJECT_NAME
    virtualenv venv
    source venv/bin/activate
    pip install simpledomcontrol
    sed -i "s/INSTALLED_APPS = \[/INSTALLED_APPS = ['sdc_core',/g" ./$PROJECT_NAME/settings.py
    python manage.py sdc_init
    npm install

This creates a new folder named Library in your development directory. This directory is the new root project directory. It contains a Django project with all SDC extensions.

In order not to forget it, we should carry out the migration right away and create a super user.

.. code-block:: sh

    python manage.py migrate
    python manage.py createsuperuser

In the next step we need to create a new Django app. We call it *main_app*:

.. code-block:: sh

    python manage.py startapp main_app

Do not forget to add *main_app* to the installed apps:

.. code-block:: python

    ...
    INSTALLED_APPS = ['daphne'] + INSTALLED_APPS + ['channels', 'sdc_tools', 'sdc_user', 'main_app']
    ...

*./Library/Library/settings.py*

Now that the *main_app* has been created, we can add a new SDC controller to the app. We call the controller *dashboard*:

.. code-block:: sh

    python manage.py sdc_cc

New Controller
--------------
The command asks three questions: select the Django app (``main_app``; the
project package ``Library`` is also listed), enter the controller name in
snake_case (``dashboard``), and select mixins for the new controller (select
none for now). In a terminal the app and mixin selection are interactive
lists.

The sdc_cc command creates the following files and links:

::

    └─ your_chosen_directory/
       └─ Library/
          ├─ Assets/
             ├─ src
                ├─ main_app -> ../../main_app/Assets/src/main_app
                └─ ...
             └─ ...
          ├─ main_app
            ├─ templates
                └─ main_app
                    └─ sdc
                        └─ dashboard.html
             ├─ Assets/
                ├─ src
                    └─ main_app
                        ├─ controller
                            └─ dashboard
                                ├─ dashboard.html  -> ../../../../../templates/main_app/sdc/dashboard.html
                                ├─ dashboard.js
                                └─ dashboard.scss
                        ├─ main_app.organizer.js
                        └─ main_app.style.scss
                ├─ tests
                    └─ main_app.test.js
             ├─ sdc_urls.py
             ├─ sdc_views.py
                 └─ ...
          ├─ Library
             └─ ...
          └─ ...


``sdc_urls.py`` and ``sdc_views.py`` hold the server side of the controller
(the URL of its HTML fragment and its ``SDCView`` class), and
``main_app.test.js`` receives a generated Jest test.

Next, we will add the other controllers we need: the 'catalog' and 'my_list'
pages, a reusable 'book_list' controller that both pages use, and a
'book_edit' controller for staff (used later on).

.. code-block:: sh

    python manage.py sdc_cc -a main_app -c catalog -m
    python manage.py sdc_cc -a main_app -c my_list -m
    python manage.py sdc_cc -a main_app -c book_list -m
    python manage.py sdc_cc -a main_app -c book_edit -m sdc_model_form

``-a`` and ``-c`` answer the first two questions. ``-m`` selects the mixins:
a bare ``-m`` means "no mixins" and skips the question, ``-m sdc_model_form``
adds the ``sdc-model-form`` mixin. These commands generate the same files as
for the dashboard controller.
Before we work with these controllers we set up the in-app navigation.

Basic Navigation
----------------

Let us first add the dashboard controller as default view to the main navigation.

.. code-block:: html

    ...
    <!-- The navigator controller from sdc_tools. -->
    <!-- data-default-controller sets the view shown for the root path. -->
    <sdc-navigator data-default-controller="dashboard">
    ...

*./Library/templates/index.html*

Next we need to edit the HTML file of the *dashboard* controller:

.. code-block:: html

    <div class="d-flex">
        <h2>Dashboard</h2>
        <div class="ms-auto">
            {% if user.is_authenticated %}
                <p class="mb-1">Hello: {{ user.get_username }}</p>
                <sdc-logout></sdc-logout>
            {% else %}
                <a class="btn btn-info navigation-links" href="/sdc-login">Login</a>
            {% endif %}
        </div>
    </div>

    <div class="container-fluid">
        <div class="row">
            <div class="col-3">
                <h3>Menu</h3>
                <p><a class="navigation-links" href="/*/catalog">Catalog</a></p>
                <p><a class="navigation-links" href="/*/my-list">My List</a></p>
            </div>
            <div class="col">
                <!-- Add a new sub container for navigation controller -->
                <div class="sdc_detail_view" data-default-controller="catalog"></div>
            </div>
        </div>
    </div>


*./Library/main_app/templates/main_app/sdc/dashboard.html*

Once the app is built and running (see `Running the app`_), you will see a
basic navigation bar on the left-hand side of the page, containing two links
and a main view of the catalog controller content.


.. include:: snippets/basic_navigation.rst

see more: :ref:`sdc-how-to-nav`


DB Model
--------

Now that navigation through the available pages has been implemented, the next
step is to fill the pages with content. To do this, we first need to create a
new database table. For this, we will use an extension of the Django ORM
(Object-Relational Mapper). In SDC, these model classes do not need to be
created manually. This can be done with a simple SDC command.

.. code-block:: sh

    python manage.py sdc_new_model -a main_app -m Book

This command generates the following:

1. A new model class named Book in:

    - ./Library/main_app/models.py

2. A new form class named BookForm in:

    - ./Library/main_app/forms.py

3. Two new HTML view templates for the Book model:

    - ./Library/main_app/templates/main_app/models/Book/Book_details.html
    - ./Library/main_app/templates/main_app/models/Book/Book_list.html

   They are also linked into ``./Library/main_app/Assets/src/main_app/models/Book/``.

see more: :ref:`sdc-new_model-core`

Now, we need to add the model fields. In this example, a book has a title, an author, text and a user relation field called 'borrowed by'.

.. include:: snippets/book_model.rst

In SDC, the model is responsible for managing its own access rights. To ensure secure authorisation, edit the 'is_authorised' method.

.. warning::

   **Models are deny-by-default.** ``SdcModel.is_authorised()`` and
   ``get_queryset()`` have **no usable defaults** — ``is_authorised`` returns
   ``False`` and ``get_queryset`` raises. A model that does not override **both**
   is fully closed and every action on it is forbidden. This is deliberate. Always
   provide both methods.

.. code-block:: python

    ...
    class Book(models.Model, SdcModel):
        ...
        @classmethod
        def is_authorised(cls, user, action, obj):
            match action:
                case 'connect':
                    return True
                case 'list_view':
                    return True
                case 'detail_view':
                    return True
                case 'load':
                    return True
                case _: # edit_form, named_form, create_form, save, create, upload, delete
                    return False

        # Which rows this user may see/operate on, per action.
        @classmethod
        def get_queryset(cls, user, action, obj):
            return cls.objects.all()
    ...

*./Library/main_app/models.py*

Create the database table and register the model in the Django admin, so you
can add some books:

.. code-block:: sh

    python manage.py makemigrations main_app
    python manage.py migrate

.. code-block:: python

    from django.contrib import admin
    from main_app.models import Book

    admin.site.register(Book)

*./Library/main_app/admin.py*

Since we do not need the forms for the books (User can not alter or create books),
the Form classes can be ignored in this case. First, we should take care of the
representation in the client.

Client-Side Data Models
-----------------------

The user should be able to browse the books as a list and read the details of the individual books. SDC offers a ListView and a DetailView for the client for this purpose.

.. code-block:: html

    {% load sdc_filter %}

    <div class="search-view-container">
        <sdc-search-view
                data-range-size="{{ range_size }}"
                data-range-start="{{ range|indexfilter:0 }}"
                data-range-end="{{ range|indexfilter:1 }}"
                data-total-count="{{ total_count }}"
                data-remove-labels="true">
            {% csrf_token %}
            {% include "elements/inline_form.html" with form=search_form %}
        </sdc-search-view>
    </div>

    {% if template_context.my_list %}
        <h3>All books you have borrowed!</h3>
    {% endif %}
    <table class="table">
        <tbody>
        {% for instance in instances %}
            <tr>
            <td>
                <this.borrow_btn data-instance="{{ instance|serialize }}" data-user="{{ user.id }}"></this.borrow_btn>
            </td>
            <td>
                <b>{{ instance.title }}</b><br>
                by: {{ instance.author }}
            </td>
            <td>
                <a class="btn btn-info navigation-links"
                   href="/*/*/sdc-detail-view&model={{ instance|to_class_name }}&pk={{ instance.pk }}">More</a>
                <!-- Modal -->

            </td>
            </tr>
        {% endfor %}
        </tbody>
    </table>

*./Library/main_app/templates/main_app/models/Book/Book_list.html*

.. code-block:: html

    {% load sdc_filter %}

    <div class="container-fluid">
        <div class="row">
            <div class="col-4">
                <h3>{{instance.title}}</h3>
                <h3>by: {{instance.author}}</h3>
            </div>
            <div class="col-8">
                <p>{{instance.text}}</p>
            </div>
        </div>
    </div>

*./Library/main_app/templates/main_app/models/Book/Book_details.html*

The list template contains two SDC concepts that go beyond plain Django
templating:

- ``<sdc-search-view>`` turns its inner Django form into a live search form
  (see :ref:`sdc-controller-label`). The ``range_size``, ``range``,
  ``total_count``, and ``search_form`` context variables are produced by the
  ``handle_search_form`` helper on the model's ``render()`` classmethod.
- ``<this.borrow_btn ...>`` is a *dynamic DOM fragment*. When the runtime
  refreshes the list, it calls the ``borrow_btn`` method on the closest
  controller around the list (the ``book_list`` controller, which we will add
  below) and reconciles its return value back into the DOM.

Wiring up the Catalog
---------------------

The catalog page and the "My List" page both show the book list with borrow
buttons. ``sdc_tools`` ships a generic ``sdc-list-view`` controller that loads
a model list and renders it. We extend it in the ``book_list`` controller and
add the ``borrow_btn`` fragment and the borrow/return handlers there, so both
pages can use ``<book-list>``.

The template of ``book_list`` only needs the container the list view renders
into:

.. code-block:: html

    <div class="list-container"></div>

*./Library/main_app/templates/main_app/sdc/book_list.html*

.. code-block:: javascript

    import {app} from 'sdc_client';
    import {SdcListViewController} from '#lib/sdc_tools/controller/sdc_list_view/sdc_list_view.js';

    class BookListController extends SdcListViewController {
        constructor() {
            super();
            this.contentUrl = "/sdc_view/main_app/book_list"; //<book-list></book-list>
            this.model_name = 'Book';
        }

        onLoad($html) {
            // Optional context for Book_list.html, e.g. data-template-context='{"my_list": true}'
            this.template_context = this.params.templateContext ?? null;
            return super.onLoad($html);
        }

        borrow_btn({instance, user}) {
            const isBorrowed = instance.borrowed_by != null;
            const isMine = instance.borrowed_by === user;
            if (isBorrowed && !isMine) {
                return `<span class="text-muted">borrowed</span>`;
            }
            const label = isMine ? 'Return' : 'Borrow';
            const action = isMine ? 'returnBook' : 'borrowBook';
            return `<button class="btn btn-primary"
                            sdc_click="${action}"
                            data-pk="${instance.id}">${label}</button>`;
        }

        borrowBook($btn, ev) {
            return this.serverCall('borrow', {pk: $btn.data('pk')});
        }

        returnBook($btn, ev) {
            return this.serverCall('return_book', {pk: $btn.data('pk')});
        }
    }

    app.register(BookListController);

*./Library/main_app/Assets/src/main_app/controller/book_list/book_list.js*

``SdcListViewController`` creates a client-side ``SdcQuerySet`` for
``model_name``, asks the server for the model's ``html_list_template`` and
drops the rendered HTML into ``.list-container``. When a listed book changes
on the server, the list refreshes itself. ``|serialize`` turns each book into
an object whose primary key is ``instance.id``.

The catalog template itself stays tiny:

.. code-block:: html

    <h2>Catalog</h2>

    <book-list></book-list>

*./Library/main_app/templates/main_app/sdc/catalog.html*

The ``sdc_click`` attribute is the declarative counterpart of the ``events``
map. Either one calls the method with the controller as ``this`` and passes
``($element, event)``.
``serverCall(...)`` invokes a matching Python method on the server-side view
of the ``book_list`` controller, which we will add next.

Server methods on a controller view
-----------------------------------

``serverCall`` is dispatched to a method on the ``SDCView`` that serves the
controller. The method name is used exactly as given: ``serverCall('borrow', …)``
calls ``borrow`` on the view. No prefix is added.

.. code-block:: python

    from sdc_core.sdc_extentions.views import SDCView, SdcLoginRequiredMixin
    from django.shortcuts import render

    from main_app.models import Book


    class BookList(SdcLoginRequiredMixin, SDCView):
        template_name = 'main_app/sdc/book_list.html'

        def get_content(self, request, *args, **kwargs):
            return render(request, self.template_name)

        def borrow(self, request, pk=None, **kwargs):
            book = Book.objects.get(pk=pk)
            if book.borrowed_by_id is None:
                book.borrowed_by = request.user
                book.save()
            return {'ok': True}

        def return_book(self, request, pk=None, **kwargs):
            book = Book.objects.get(pk=pk)
            if book.borrowed_by_id == request.user.id:
                book.borrowed_by = None
                book.save()
            return {'ok': True}

*./Library/main_app/sdc_views.py*

The first argument is the Django ``HttpRequest``, because server calls use
HTTP by default. The keys of the ``serverCall`` arguments arrive as keyword
arguments. ``SdcLoginRequiredMixin`` (or
``SdcGroupRequiredMixin`` for group-based access) hides the controller from
anonymous visitors. See :ref:`sdc-controller-label` for the full list of
``AbstractSDC`` hooks available on the client.

A few things worth knowing about ``serverCall``:

- **The method name is matched verbatim.** ``serverCall('borrow', …)`` invokes a
  method named exactly ``borrow``. ``return`` is a Python keyword, so the view
  method for returning a book is called ``return_book``.
- **The first argument depends on the transport.** Over HTTP (the default) it is
  the ``HttpRequest``. With ``SERVER_CALL_VIA_WEB_SOCKET = True`` it is the
  ``SDCConsumer`` instead, and the user is ``consumer.scope["user"]``. Methods
  can be normal or ``async def`` methods with both transports.
- **Name guard (security):** method names that start with ``_`` or that collide
  with framework internals (``dispatch``, ``get_queryset``, ``is_authorised``, …)
  are rejected. Name your callables plainly.
- Returning a ``dict``/``list`` sends it straight back to the client's
  ``.then(...)``.

.. note::

   **HTTP vs WebSocket transport.** ``serverCall`` uses one transport for the whole
   app, chosen by a single flag — there is no per-call option. The default is
   **HTTP POST**. To send server calls over the WebSocket instead, set
   ``SERVER_CALL_VIA_WEB_SOCKET = True`` in ``settings.py``; SDC passes it into
   the page as ``window.SERVER_CALL_VIA_WEB_SOCKET`` in ``base.html``. Leave it
   ``False`` (the default) to use plain HTTP, which needs no ASGI/WebSocket wiring
   for the call itself. The flag only affects ``serverCall``: model querysets
   always use the WebSocket.

Registering the model on the client
-----------------------------------

The ``Book`` model class needs to be available to the browser so
``querySet('Book')`` knows what to instantiate. You don't write this class
yourself: ``python manage.py sdc_make_model_js`` generates
``Assets/src/models/Book.js`` from the Django model, together with
``Assets/src/models/src.js``, which registers every SDC model.
``index.organizer.js`` imports ``src.js``. The gulp build (``yarn build`` or
``yarn develop``) runs ``sdc_make_model_js`` for you, so after ``sdc_new_model``
a rebuild is enough. The generated registration looks like this:

.. code-block:: javascript

    import Book from './Book.js';
    import { registerModel } from 'sdc_client';

    registerModel("Book", Book);

*./Library/Assets/src/models/src.js* (generated, do not edit)

The client-side ``Book`` class mirrors the fields of the Django model. The
runtime synchronizes field values through ``syncForm()`` and
``syncModelToForm()`` so a given model instance and its form stay in lock step
(see :doc:`sdc_model`).

Live updates over WebSocket
---------------------------

``SdcQuerySet`` opens a WebSocket channel while it is alive. When another
browser updates a ``Book`` the matching queryset instance receives the event
and re-renders the list view automatically. No extra code is needed for the
catalog — the list view subscribes on your behalf.

On the server, ``save()`` and ``delete()`` send these events. ``update()`` only
does so with ``Book.objects.filter(...).update(..., sdc_notify=True)`` (see
:doc:`sdc_model`).

To react to model pushes yourself, for example on the dashboard, create a
queryset, load it, and assign handlers. The handlers receive an **array** of
the changed models. Updates are only pushed for rows the queryset has loaded,
and new rows only if they match the queryset's filter.

.. code-block:: javascript

    async onLoad($html) {
        this.books = this.querySet('Book');
        await this.books.load();
        this.books.onUpdate = (books) => {
            books.forEach((book) => trigger('pushMsg', `${book.title} was updated`));
        };
        this.books.onCreate = (books) => {
            books.forEach((book) => trigger('pushMsg', `New book: ${book.title}`));
        };
        return super.onLoad($html);
    }

The global ``pushMsg`` and ``pushErrorMsg`` events are picked up by the
``sdc-alert-messenger`` controller that ``sdc_tools`` injects into the shell.

The "My List" page
------------------

The "My List" page reuses ``<book-list>`` but narrows the queryset to the
current user. The list view reads ``filter`` from its ``data-*`` attributes
(``this.params``); ``BookListController`` also reads ``templateContext``.

.. code-block:: html

    <h2>My books</h2>

    <book-list
        data-filter='{"borrowed_by": {{ user.id }}}'
        data-template-context='{"my_list": true}'>
    </book-list>

*./Library/main_app/templates/main_app/sdc/my_list.html*

``data-*`` attributes are parsed into native JavaScript values, so the
``data-filter`` JSON is delivered to ``this.params.filter`` as an object.
jQuery turns ``data-template-context`` into the key ``templateContext``.
``BookListController`` passes it on as ``template_context``, which the server
provides to ``Book_list.html`` as the variable ``template_context``; that is
what the ``{% if template_context.my_list %}`` branch keys off of.

Book details and modal navigation
---------------------------------

The catalog rows link to a detail page through a relative navigator path. The
``sdc_tools`` app ships a ready-made ``sdc-detail-view`` that only needs the
model name and primary key:

.. code-block:: html

    <!-- The link was generated in Book_list.html -->
    <a class="btn btn-info navigation-links"
       href="/*/*/sdc-detail-view&model=Book&pk={{ instance.pk }}">More</a>

Any ``<a>`` with the class ``navigation-links`` is intercepted by the navigator:
it cancels the browser navigation and calls ``goTo`` with the link's ``href``.
The ``href`` is an SDC path, not a real URL, and it carries client params as a
query string that arrive in ``this.params`` of the target controller.

When the navigator resolves the link it injects a ``<sdc-detail-view
data-model="Book" data-pk="...">`` element into a nested ``sdc_detail_view``
container. The views of a path render into **nested** ``sdc_detail_view``
containers, so a deeper view opens *inside* its parent — give a view its own
``<div class="sdc_detail_view"></div>`` when you want children to nest below it,
and leave it out when a deeper link should replace the current view instead. If
the chosen placeholder carries ``data-modal="#myModal"`` the navigator opens the
matching Bootstrap modal, renders the detail view inside it, and closes the modal
(navigating back to the parent level) when it is dismissed — see
:ref:`sdc-how-to-nav` for the modal markup.

Editing books as staff
----------------------

So far users can only browse books. To allow staff members to create or edit
books, relax the authorization rules and add a model form. ``sdc-model-form``
wraps the generated ``BookForm`` and takes care of create vs. edit mode,
validation errors, and redirects.

First, widen the authorization so staff can edit:

.. code-block:: python

    @classmethod
    def is_authorised(cls, user, action, obj):
        if action in ('connect', 'load', 'list_view', 'detail_view'):
            return True
        if user.is_authenticated and user.is_staff:
            return action in ('edit_form', 'create_form', 'named_form',
                              'save', 'create', 'delete')
        return False

The simplest way to show a form is the ready-made ``<sdc-model-form>``
controller. Put it into any template; without ``data-pk`` it creates a new
book, with ``data-pk`` it edits that book:

.. code-block:: html

    <sdc-model-form
        data-model="Book"
        data-form_header="New book"
        data-next="..">
    </sdc-model-form>

``data-next=".."`` navigates one level up after a successful save. Other
supported options are covered in :ref:`sdc-controller-label`, including
``data-reset_on_save``, ``data-auto_save``, and ``data-editing_after_save``.
Write multi-word option names with an underscore: jQuery turns dashed names
such as ``data-form-header`` into camelCase keys, which the form ignores.

If a page needs its own behavior on top of the generic form, use
``sdc-model-form`` as a mixin instead. That is what the ``book_edit``
controller does: we created it with ``-m sdc_model_form``, so its generated
registration already reads ``.addMixin("sdc-model-form")``. With the mixin, the
page template must provide the form and its ``.form-container`` itself:

.. code-block:: html

    <form>
        <div class="form-container"></div>
        <button class="btn btn-success" type="submit">Save</button>
    </form>

*./Library/main_app/templates/main_app/sdc/book_edit.html*

.. code-block:: javascript

    import {AbstractSDC, app} from 'sdc_client';

    class BookEditController extends AbstractSDC {
        constructor() {
            super();
            this.contentUrl = "/sdc_view/main_app/book_edit";
        }

        onLoad($html) {
            this.model_name = 'Book';
            return super.onLoad($html);
        }

        titleUpper() {
            this.model.title = (this.model.title || '').toUpperCase();
        }
    }

    app.register(BookEditController, false).addMixin("sdc-model-form");

*./Library/main_app/Assets/src/main_app/controller/book_edit/book_edit.js*

Mixing in ``sdc-model-form`` adds its event map and submit pipeline to the
concrete controller. ``model_name`` must be set before ``super.onLoad()``,
because the mixin's ``onLoad`` loads the model. ``this.model`` is then the bound
``SdcModel`` instance — mutating it is enough, because the form fields stay in
sync.

The page gets the book to edit from ``this.params``, so staff can open it with a
navigation link, for example in ``Book_list.html``:

.. code-block:: html

    {% if user.is_staff %}
        <a class="navigation-links" href="./book-edit?pk={{ instance.pk }}&next=..">Edit</a>
    {% endif %}

Without ``pk`` (``./book-edit?next=..``) the same page creates a new book.

Named forms
-----------

A model can expose several forms. Define the form class:

.. code-block:: python

    class SmallBookForm(ModelForm):
        class Meta:
            model = Book
            fields = ["title"]

*./Library/main_app/forms.py*

Declare each form in ``SdcMeta`` and select it per controller with
``data-form_name``. The staff ``is_authorised`` above already allows the
``named_form`` action that loading a named form needs.

.. code-block:: python

    class SdcMeta:
        edit_form = "main_app.forms.BookForm"
        create_form = "main_app.forms.BookForm"
        small = "main_app.forms.SmallBookForm"
        html_list_template = "main_app/models/Book/Book_list.html"
        html_detail_template = "main_app/models/Book/Book_details.html"

.. code-block:: html

    <sdc-model-form data-model="Book"
                    data-pk="{{ instance.pk }}"
                    data-form_name="small"></sdc-model-form>

*For example in ./Library/main_app/templates/main_app/models/Book/Book_details.html*

You can also select a named form through a navigator link with a ``form_name``
query parameter, which arrives in ``this.params.form_name``:

.. code-block:: html

    <a class="navigation-links"
       href="./sdc-model-form?model=Book&pk={{ instance.pk }}&form_name=small&next=..">Quick edit</a>

The server looks the name up on ``SdcMeta``. Loading a form with an unknown
name fails with an error; when saving, an unknown name falls back to
``edit_form``. The chosen form name is remembered on the form and sent back on
save, so edits go through the same named form.

Feedback and auto-submitting forms
----------------------------------

The ``sdc-alert-messenger`` controller displays short-lived notifications from
the ``pushMsg`` and ``pushErrorMsg`` events. ``sdc_init`` already adds it to
``templates/index.html``; you can fire messages from anywhere:

.. code-block:: javascript

    import {trigger} from 'sdc_client';
    trigger('pushMsg', 'Saved!');
    trigger('pushErrorMsg', 'Something went wrong');

For classic Django forms that do not need the full model pipeline, use the
``sdc-auto-submit`` mixin: create the controller that contains the form with
``python manage.py sdc_cc -a main_app -c contact -m sdc_auto_submit`` (or add
``.addMixin("sdc-auto-submit")`` to its registration) and give the form the
``ajax-form`` class. The mixin then intercepts submit, posts over AJAX, maps
server-rendered field errors back, and emits ``pushMsg`` or ``pushErrorMsg``
automatically. The ``ajax-form`` class alone does nothing.

.. code-block:: html

    <form class="ajax-form" action="{% url 'contact' %}" method="post">
        {% csrf_token %}
        {{ form }}
        <button class="btn btn-primary" type="submit">Send</button>
    </form>

Login, logout and groups
------------------------

The ``sdc_user`` app ships ready-made login, register, and logout controllers.
The dashboard template used ``<sdc-logout>`` and ``/sdc-login`` — both are
provided by ``sdc_user`` out of the box. To restrict a page to logged-in users
or to a group, use the server-side mixins:

.. code-block:: python

    from sdc_core.sdc_extentions.views import (SDCView, SdcLoginRequiredMixin,
                                               SdcGroupRequiredMixin)

    class MyList(SdcLoginRequiredMixin, SDCView):
        template_name = 'main_app/sdc/my_list.html'
        raise_exception = True

        def get_content(self, request, *args, **kwargs):
            return render(request, self.template_name)


    # Created with: python manage.py sdc_cc -a main_app -c admin_only -m
    class AdminOnly(SdcGroupRequiredMixin, SDCView):
        group_required = ['Editor']
        staff_allowed = True    # defaults to False — opt in to allow staff
        template_name = 'main_app/sdc/admin_only.html'

        def get_content(self, request, *args, **kwargs):
            return render(request, self.template_name)

.. warning::

   ``staff_allowed`` defaults to **False** on group-required views. If you want any
   staff user to pass a group-gated view, set ``staff_allowed = True`` explicitly.
   Likewise, set ``raise_exception = True`` to return a ``403`` instead of
   redirecting to the login flow.

Unauthorized requests are redirected to the login flow. On the client the
``login`` and ``logout`` application events are broadcast so any controller can
react — for example to hide admin menu entries.

URL parameters and ``sdc_update_url``
-------------------------------------

Detail pages frequently take a primary key in their URL. Edit
``main_app/sdc_urls.py`` to add a parameter:

.. code-block:: python

    urlpatterns = [
        path('book_edit/<int:pk>', sdc_views.BookEdit.as_view(),
             name='scd_view_main_app_book_edit'),
    ]

Then regenerate the JavaScript ``contentUrl`` with:

.. code-block:: sh

    python manage.py sdc_update_url

After running the command the controller's ``contentUrl`` becomes
``/sdc_view/main_app/book_edit/%(pk)s`` and the tag is rendered with
``data-pk``. See :ref:`sdc-how-to-nav` for how to pass these values through
the navigator.

Lifecycle recap
---------------

Every controller goes through the same lifecycle, which is worth reading
alongside :ref:`sdc-controller-label`:

1. ``constructor`` — define ``contentUrl`` and event maps.
2. ``this.params`` is filled from the ``data-*`` attributes (``onInit()`` is
   no longer called).
3. ``onLoad($html)`` — read ``this.params`` and mutate the freshly-fetched HTML before nested
   controllers load.
4. ``willShow()`` — run once children are ready but before the first refresh.
5. ``onRefresh()`` — called every time ``refresh()``/``reload()`` runs.
6. ``onRemove()`` — cleanup. It cannot cancel the removal.

A minimal annotated controller for the dashboard:

.. code-block:: javascript

    import {AbstractSDC, app} from 'sdc_client';

    class DashboardController extends AbstractSDC {
        constructor() {
            super();
            this.contentUrl = "/sdc_view/main_app/dashboard";
            this.events.unshift({
                click: {
                    '.refresh-btn': function ($elem, ev) {
                        this.refresh();
                    },
                },
            });
        }

        onLoad($html) {
            this.welcome = this.params.welcome ?? 'Welcome';
            $html.find('.heading').text(this.welcome);
            return super.onLoad($html);
        }

        onRefresh() {
            return super.onRefresh();
        }
    }

    app.register(DashboardController);

Safe DOM updates
----------------

When removing or replacing parts of the DOM that contain SDC controllers, use
the safe helpers instead of raw jQuery operations so child controllers, model
connections, and events are torn down cleanly:

.. code-block:: javascript

    this.$container.find('.old-section').safeRemove();
    this.$container.find('.slot').safeReplace($newFragment);

Testing the app
---------------

``sdc_init`` scaffolds a Jest test setup under ``Assets/tests``, and ``sdc_cc``
adds a test for every new controller to ``main_app/Assets/tests/main_app.test.js``.
Test files must be named ``*.test.js`` and live in ``<app>/Assets/tests/``.
Run them from the project root with:

.. code-block:: sh

    npm run sdc_test

The test setup starts a Django test server with its own database. A controller
test creates the controller with ``test_utils.get_controller()`` and asserts on
the resulting DOM or on state changes:

.. code-block:: javascript

    import {test_utils} from 'sdc_client';

    describe('Catalog', () => {
        let controller;

        beforeEach(async () => {
            controller = await test_utils.get_controller('catalog', {}, '');
        });

        test('Load Content', async () => {
            expect($('body').find('catalog').length).toBeGreaterThan(0);
        });
    });

Pages that require a login, like the catalog, need a logged-in test user. Seed
the test database with a Python script (``DB_PYTHON_SCRIPT`` in
``Assets/.sdc_env``) that calls
``sdc_core.sdc_extentions.test_utils.register_test_user(username, password)``,
and switch users in the test with ``test_utils.login(username)`` and
``test_utils.logout()``.

The Django side can be tested with the regular test runner. Server-call
methods and authorization rules are plain Python and do not need WebSocket
plumbing to be exercised.

General styling and HTML header
-------------------------------

Let us now add a background image and a favicon to the static directory
(``sdc_init`` already created ``Assets/static/img/`` with a default favicon):

::

    └─ your_chosen_directory/
       └─ Library/
          ├─ Assets/
             ├─ static
                └─ img
                   ├─ favicon.png
                   └─ lib.png
             └─ ...
          ├─ Library
             └─ ...
          └─ ...

.. raw:: html

    (<a href="_static/lib.png" target="_blank">lib</a>, <a href="_static/favicon.png" target="_blank">favicon</a>)

Then you need to add the background image to the *index.style.scss*

.. code-block:: scss

    @use ...

    body {
        background-image: url("/static/img/lib.png");

        background-repeat: no-repeat;
        background-size: cover;
        background-position: center;

        .main-page-frame {
            background-color: #ffffff44;
        }
    }

*./Library/Assets/src/index.style.scss*

and the favicon image to the *templates/base.html*

.. code-block:: html

    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0, user-scalable=no">
        ...

        <link href="{% static 'img/favicon.png' %}" rel="shortcut icon">

        ...
        {% block scripts %}{% endblock %}
    </head>

*./Library/templates/base.html*

Running the app
---------------

Once all files are in place, build the client assets and start the Django
development server:

.. code-block:: sh

    # From the project root in one terminal:
    npm run develop   # builds once, then rebuilds on file change

    # And in another terminal:
    python manage.py migrate
    python manage.py runserver

``npm run build`` builds once for production. The build also regenerates the
client model classes (``sdc_make_model_js``) and the file links. The watcher of
``npm run develop`` only rebuilds the JavaScript and styles; after adding a new
model or controller, restart it.

Open ``http://127.0.0.1:8000/`` and log in. The dashboard should render with
the navigation menu, the catalog list should populate, and borrowing a book
should immediately update every other browser window looking at the same
list — that is the live WebSocket sync described in :doc:`sdc_model`.

Cheat sheet
-----------

Naming map::

    controller "catalog"  →  class CatalogController  →  server class Catalog
                          →  tag <catalog>  →  contentUrl /sdc_view/main_app/catalog
    model "Book"          →  registerModel("Book", Book)  →  this.querySet('Book')
    serverCall('borrow', a)  →  server method  def borrow(self, request, **a)

Lifecycle order::

    constructor → this.params = data-* → onLoad($html) → willShow() → onRefresh()   …   onRemove()

CLI you will use constantly:

.. code-block:: sh

    python manage.py sdc_cc -a <app> -c <controller_snake>   # new controller pair
    python manage.py sdc_new_model -a <app> -m <ModelCamel>  # new SdcModel + form + templates
    python manage.py sdc_make_model_js                       # (re)generate client model classes
    python manage.py sdc_update_url                          # after changing URL patterns
    python manage.py sdc_update_links                        # re-link app Assets/tests/templates

Common gotchas
--------------

- **Models are deny-by-default.** Always override **both** ``is_authorised`` and
  ``get_queryset``, or the model is fully closed.
- **``staff_allowed`` defaults to ``False``** on group-required views — set it
  ``True`` to admit staff.
- **``serverCall`` names match exactly** and may not start with ``_`` or be a
  framework method.
- **Do not register controllers by hand** — ``sdc_cc`` edits the organizer; if you
  move files, rerun ``sdc_update_links`` / fix the organizer import.
- **Use the safe DOM helpers** (``safeRemove()``, ``safeReplace()``,
  ``safeEmpty()``) when tearing down DOM that contains controllers, so their
  ``onRemove`` runs.
- **WebSockets need ASGI.** Run with ``daphne``/``runserver`` (ASGI) — model sync
  (and ``serverCall`` when ``SERVER_CALL_VIA_WEB_SOCKET`` is on) will not work under
  a pure WSGI server.

What to explore next
--------------------

The library app already exercises the central ideas of SDC, but there is much
more available in the runtime. Good next steps are:

- :ref:`sdc-controller-label` — full controller API, event maps, mixins and
  the built-in ``sdc_tools`` controllers.
- :doc:`sdc_model` — advanced queryset usage, relationship serialization, file
  uploads and connection lifecycle.
- :ref:`sdc-how-to-nav` — navigator paths, parametrized navigation, and modal
  subviews.
- :doc:`client` — the bootstrap flow, tag registration and dynamic DOM
  fragments used by the ``borrow_btn`` handler above.

