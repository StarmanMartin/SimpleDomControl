.. _sdc-controller-label:

SDC Controllers
===============

An SDC controller is the main browser-side unit of behavior. It is a JavaScript
class that extends ``AbstractSDC`` and is bound to a custom HTML tag.

Controllers connect:

- the Django-rendered HTML fragment
- the controller lifecycle
- delegated DOM events
- refresh and reconciliation
- server calls
- model/queryset access

Creating a controller
---------------------

The recommended way to create a new controller is:

.. code-block:: sh

   python manage.py sdc_cc -a <django_app_name> -c <controller_name>

Use snake_case for the generated controller name. The command creates the
template, JavaScript, and style files and wires the corresponding Django view
entry point.

Server side of a controller
---------------------------

A typical SDC controller corresponds to a Django ``SDCView`` entry that renders
its HTML fragment through ``get_content()``.

Example:

.. code-block:: python

   class MainView(SDCView):
       template_name = "main_app/sdc/main_view.html"

       def get_content(self, request, *args, **kwargs):
           return render(request, self.template_name)

The client-side controller points its ``contentUrl`` at that endpoint.

``get_content()`` can also send data to the client controller. Return a tuple
``(html, data)``: ``html`` is the rendered response (or a string), ``data`` any
JSON-serialisable value. The controller receives it as the second argument of
``onLoad(html, data)`` and as ``this.contentData``:

.. code-block:: python

   def get_content(self, request, *args, **kwargs):
       books = Book.objects.filter(owner=request.user)
       return render(request, self.template_name, {"books": books}), {"count": books.count()}

.. code-block:: javascript

   onLoad($html, data) {
     this.bookCount = data.count;
     return super.onLoad($html, data);
   }

Example:

.. code-block:: javascript

   class MainViewController extends AbstractSDC {
     constructor() {
       super();
       this.contentUrl = "/sdc_view/main_app/main_view";
     }
   }

Client files
------------

An SDC controller usually has three client-related files:

- ``<controller>.js``
- ``<controller>.scss``
- ``<controller>.html`` linked to the Django template

The JavaScript controller
-------------------------

Controllers extend ``AbstractSDC``.

Important instance properties
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

``contentUrl``
   Backend endpoint for the controller HTML fragment.

``contentReload``
   If true, the HTML is reloaded instead of using cached content.

``events``
   Event definition objects merged into one controller event map.

``load_async``
   If true, parent initialization does not wait for this controller.

``$container``
   jQuery wrapper for the controller DOM element.

Lifecycle
---------

The controller lifecycle has these main steps:

1. constructor
2. ``this.params`` is set from the controller tag's ``data-*`` attributes
3. ``onLoad($html)``
4. nested controller/content preparation
5. ``willShow()``
6. ``onRefresh(originController)``
7. repeated refreshes as needed
8. ``onRemove()`` during cleanup

.. _sdc-controller-label-params:

``this.params``
^^^^^^^^^^^^^^^

Before ``onLoad()`` runs, the runtime reads all ``data-*`` attributes of the
controller tag into the object ``this.params``. Values are converted to numbers,
booleans, or strings where possible.

The keys follow jQuery's ``.data()`` naming: dashes in attribute names become
camelCase, underscores are kept.

.. code-block:: html

   <book-list data-user-id="7" data-active="true" data-form_name="small"></book-list>

.. code-block:: javascript

   onLoad($html) {
     this.params.userId;    // 7
     this.params.active;    // true
     this.params.form_name; // "small"
   }

Parameters passed through a navigation link (``/view-a?name=Max``) end up in
``this.params`` in the same way, with the query key unchanged
(``this.params.name``).

.. note::

   ``onInit()`` is no longer called by the runtime. Read ``this.params`` in
   ``onLoad()`` instead.

``onLoad(html, data)``
^^^^^^^^^^^^^^^^^^^^^^

Runs after the HTML fragment has been fetched and before nested controllers are
replaced. This is the normal place to read ``this.params`` and to mutate or
extend the loaded HTML. ``$html`` is a jQuery object, or ``null`` when the
controller has no ``contentUrl``. ``data`` is the second value of
``get_content()`` (``{}`` if it returns only the HTML; ``undefined`` without
``contentUrl``); it is also stored in ``this.contentData``. ``onLoad()`` runs
only once per controller instance.

``willShow()``
^^^^^^^^^^^^^^

Runs after child content has been prepared and before the refresh phase
finishes.

``onRefresh(originController)``
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Runs after event wiring and DOM updates are complete.

``onRemove()``
^^^^^^^^^^^^^^

Runs when the controller is being removed, after its querysets are closed and
its child controllers are removed. The return value does not stop the removal:
``safeRemove()``, ``safeEmpty()`` and ``safeReplace()`` always remove the DOM
element. Use ``onRemove()`` for cleanup only.

Example controller
------------------

.. code-block:: javascript

   class CatalogController extends AbstractSDC {
     constructor() {
       super();
       this.contentUrl = "/sdc_view/main_app/catalog";
       this.events.unshift({
         click: {
           ".reload-button": function ($elem, event) {
             this.reloadList();
           },
         },
       });
     }

     onLoad($html) {
       this.category = this.params.category ?? "all";
       $html.find(".heading").text(`Category: ${this.category}`);
       return super.onLoad($html);
     }

     reloadList() {
       return this.reload();
     }
   }

DOM events
----------

SDC delegates browser events through the runtime rather than binding handlers
directly to each node every time content changes.

You can define events declaratively. The values of the map must be functions.
They are called with the controller as ``this`` and the arguments
``($elem, event)``:

.. code-block:: javascript

   this.events.unshift({
     click: {
       ".save-button": function ($elem, event) {
         this.save();
       },
       ".delete-button": function ($elem, event) {
         this.removeItem($elem.data("id"));
       },
     },
     submit: {
       "form": function ($form, event) {
         event.preventDefault();
         this.submitForm($form[0]);
       },
     },
   });

Use ``function`` rather than arrow functions so that ``this`` is the controller.

Or directly in HTML with ``sdc_<event>`` attributes. The attribute value is the
name of a controller method, which is called with the same ``($elem, event)``
arguments:

.. code-block:: html

   <button sdc_click="save">Save</button>

The attribute may list several method names separated by spaces. The method is
also called on every parent controller that defines it, until a handler calls
``event.stopPropagation()``. See :ref:`sdc-client-dom-events` for the exact
dispatch rules.

Refresh and reconciliation
--------------------------

Controllers expose three important DOM update helpers:

``refresh()``
   Re-runs controller replacement and dynamic ``<this.*>`` handler blocks in the
   controller subtree.

``reload()``
   Loads the HTML fragment for ``contentUrl`` and reconciles it into the
   existing DOM. The fragment is cached per tag name, so ``reload()`` fetches it
   again from the server only if ``contentReload`` is ``true`` (or the URL
   contains ``%(...)s`` placeholders, which sets ``contentReload``
   automatically). ``app.cleanCache()`` clears the cache for all tags.

``reconcile($virtualNode, $realNode = null)``
   Diffs virtual and real DOM trees and preserves matching branches where
   possible.

The reconciliation step is important because it helps preserve stable DOM nodes,
especially form elements, across updates.

Mixins
------

Controllers can aggregate other controller classes as mixins through
``app.register(...).addMixin(...)``. Mixin methods and event definitions are
merged into the concrete controller instance.

.. code-block:: javascript

   app.register(BookEditController).addMixin("sdc-model-form");

- ``addMixin`` only works on the object returned by the first registration of
  a tag. If the tag is already registered and ``overwrite`` is not set
  (``app.register(Controller, true)``), ``addMixin`` does nothing.
- Lifecycle methods of a mixin (``onLoad``, ``willShow``, ``onRefresh``, …) run
  only if the controller calls the matching ``super`` method, for example
  ``return super.onLoad($html);``.
- A mixin can also be applied to a single element by appending its tag name to
  the controller tag with an underscore:
  ``<book-edit_sdc-auto-submit></book-edit_sdc-auto-submit>``.

Server calls
------------

Use ``serverCall(methodName, args)`` to invoke a backend method associated with
the controller.

Example:

.. code-block:: javascript

   approve() {
     return this.serverCall("approve", { approved: true });
   }

``serverCall("approve", …)`` invokes the method named exactly ``approve`` on the
``SDCView`` that serves the controller. No prefix is added. The keys of ``args``
are passed as keyword arguments, and the return value is sent back to the client
as the result of the ``serverCall`` promise:

.. code-block:: python

   class Catalog(SDCView):
       def approve(self, request, approved=False, **kwargs):
           return {"approved": approved}

The first argument depends on the transport. Over HTTP (the default) it is the
Django ``HttpRequest``. Over WebSocket it is the ``SDCConsumer``, and the user is
available as ``consumer.scope["user"]``. Server methods can be normal or
``async def`` methods with both transports; over WebSocket, normal methods run in
a worker thread, so they can use the Django ORM directly. The return value is
encoded with Django's ``DjangoJSONEncoder`` (dates, decimals, lazy
translations). Return ``{"is_error": True, "msg": ...}`` over WebSocket to reject
the ``serverCall`` promise with an error message.

.. warning::

   **Name guard (security).** Method names that start with ``_`` or that collide
   with framework internals (``dispatch``, ``get_queryset``, ``is_authorised``, …)
   are rejected. Name your callables plainly.

.. note::

   **Transport.** ``serverCall`` uses one transport for the whole app, chosen by a
   single flag — there is no per-call option. The default is **HTTP POST**. Set
   ``SERVER_CALL_VIA_WEB_SOCKET = True`` in ``settings.py`` (exposed to the client
   as ``window.SERVER_CALL_VIA_WEB_SOCKET``) to route calls over the WebSocket
   instead; that transport requires an ASGI server such as ``daphne``.

Server call details:

- ``serverCall`` reads the Django app name from ``contentUrl``, which must
  contain ``sdc_view/<app>``. Otherwise it logs an error and returns
  ``undefined`` instead of a promise.
- ``args`` should be a plain object; its keys become keyword arguments.
  Without ``args`` the method gets no extra arguments; any other value is
  passed as the keyword argument ``arg0``.
- Over HTTP the call is a POST to the controller's content URL, with
  ``%(...)s`` placeholders already filled in. The promise resolves with the
  return value of the Python method. If the method returns an ``HttpResponse``,
  that response is sent unchanged: an error status (for example
  ``send_error()``) rejects the promise with the jQuery XHR object, a success
  response resolves it with ``undefined``.
- Over WebSocket the promise resolves with the return value (the first yielded
  value for a generator). If the method raises an exception or
  ``PermissionDenied``, the promise rejects with ``null``. Pending calls reject
  with ``{}`` when the socket closes; the socket reconnects after one second.
- Messages: if the HTTP return value is an object with ``msg`` or ``header``,
  the client triggers ``pushMsg(header, msg)``. Error responses with ``msg`` or
  ``header`` (HTTP error JSON, WebSocket errors) trigger
  ``pushErrorMsg(header, msg)``. ``sdc-alert-messenger`` displays both. This
  works the same over HTTP and over WebSocket.

Forms and models
----------------

Controllers can create querysets with ``querySet(modelName, modelQuery)`` and
use the built-in model form submit pipeline.

The default model form flow:

- reads the bound ``SdcModel`` from the form metadata
- synchronizes form values back into the model
- uses ``save()`` or ``create()`` automatically
- clears or re-renders validation errors
- notifies the current controller and descendant controllers through optional
  callbacks

See :doc:`sdc_model` for the model side of that behavior.

Model form hooks
^^^^^^^^^^^^^^^^

Forms rendered by a model (edit or create form) get the attribute
``sdc_submit="submitModelFormDistributor"`` unless they already have an
``sdc_submit`` attribute. On submit, the closest controller's
``submitModelFormDistributor($form, event)`` picks the first available handler:

1. ``_submitModelForm($form, event)``
2. ``submitModelForm($form, event)``
3. ``defaultSubmitModelForm($form, event)``

Define ``submitModelForm()`` to customize the submit and call
``super.defaultSubmitModelForm($form, e)`` for the default behavior, as
``sdc-model-form`` does:

.. code-block:: javascript

   submitModelForm($form, e) {
     return super.defaultSubmitModelForm($form, e).then((res) => {
       // res is the result of model.save() / model.create()
     });
   }

``defaultSubmitModelForm($form, event)``
   Calls ``event.stopPropagation()`` and ``event.preventDefault()``, copies the
   form values into the model bound to the form (``model.syncForm($form)``),
   and calls ``model.save({formName, data})`` if the model has an id ``>= 0``,
   otherwise ``model.create({data})``. Returns a promise:

   - On success it clears the form errors, calls
     ``submit_model_form_success(response)`` on the controller and on every
     descendant controller (``iterateAllChildren()``) that defines it, and
     resolves with the result of ``save()`` / ``create()``. ``response`` is the
     server response (the first one for ``save()``).
   - On failure it reconciles the returned form HTML (``data.html``) into the
     form's first ``.container-fluid``, calls ``submit_model_form_error(data)``
     on the controller and its descendants, and rejects with ``data``.

.. note::

   The submit is a normal DOM event (see :ref:`sdc-client-dom-events`), so
   without ``stopPropagation()`` it would also reach the parent controllers.
   A custom ``submitModelForm()`` that does not call
   ``defaultSubmitModelForm()`` should call ``e.preventDefault()`` and
   ``e.stopPropagation()`` itself.

.. _sdc-controller-api-reference:

Controller API reference
------------------------

This section lists the ``AbstractSDC`` members that are not described above.

Properties
^^^^^^^^^^

``params``
   Object with the converted ``data-*`` values of the controller tag. See
   :ref:`sdc-controller-label-params`.

``parentController``
   Read-only. The controller that contains this controller. Top-level
   controllers in the page have ``app.rootController`` as parent; global
   controllers have ``app.globalRootController``.

``childController``
   Read-only. Object mapping the camelCase tag name of each child controller
   to an array of instances, for example
   ``this.childController.bookList[0]`` for a ``<book-list>`` child. Only
   direct children are listed.

``mixins``
   Object mapping mixin class names to the mixin instances of this controller
   (see `Mixins`_).

``autoRedirect``
   Set by the runtime when the request for the controller HTML is answered
   with a 301 redirect (``send_redirect()`` in ``get_content()``): the value is
   the redirect link (``url-link``), including when ``contentReload`` is true.
   ``sdc-navigator`` consumes it to follow the redirect; successful loads and
   other loading errors reset it to ``null``.

``$container``
   jQuery object of the controller element. After reconciliation it can point
   to a different (kept) DOM node, so do not store it elsewhere.

``contentUrl``, ``contentReload``, ``load_async``, ``events``
   See `Important instance properties`_.

Methods
^^^^^^^

``find(selector)``
   Short form of ``this.$container.find(selector)``. Also finds elements
   inside child controllers.

``refresh()``, ``reload()``, ``reconcile($virtualNode, $realNode = null)``
   See `Refresh and reconciliation`_.

``post(url, args)`` and ``get(url, args)``
   Send an AJAX request to ``url`` with ``args`` (``app.post`` /
   ``app.get``). The request carries ``_method=api``, so a Django ``SDCView``
   handles it in ``post_api()`` / ``get_api()``. The promise resolves with the
   response body. Afterwards the controller is refreshed, unless the body has
   ``status: "redirect"``; then ``onNavLink`` is triggered with its
   ``url-link``.

``submitForm(form, url = form.action, method = form.method)``
   Sends the DOM form ``form`` as ``FormData`` (files included) and refreshes
   the controller. Redirect responses (``status: "redirect"`` or HTTP 301 from
   ``send_redirect()``) trigger ``onNavLink`` instead. See
   ``app.submitFormAndUpdateView`` in :ref:`sdc-client-app`.

``serverCall(methodName, args)``
   See `Server calls`_.

``querySet(modelName, modelQuery = {})``
   Creates an ``SdcQuerySet`` for the model and registers it with the
   controller. ``remove()`` closes all registered querysets. See
   :doc:`sdc_model`.

``newModel(modelName, modelQuery = {})``
   Deprecated alias of ``querySet()``; logs a warning.

``noOpenModelRequests()``
   Returns a promise that resolves when none of the controller's querysets has
   an open request.

``controller_name()``
   Human-readable name of the controller. The default is built from the tag
   name (``book-list`` → ``Book List``). ``sdc-navigator`` uses it for the
   breadcrumbs; override it for a better title.

``addEvent(event, selector, handler)``
   Adds one handler to the controller's event map, like an entry in
   ``events``. It applies to matching elements from the next refresh on.

``getEvents()``
   Returns the merged event map of ``events`` and the mixins' ``events``. The
   result is built on the first call and cached, so changes to ``this.events``
   after that are ignored; use ``addEvent()`` instead.

``iterateAllChildren()``
   Returns a flat array of all descendant controllers (depth first).

``remove()``
   Closes the controller's querysets, removes its child controllers, calls
   ``onRemove()``, unsubscribes it from all application events (``allOff``),
   removes it from its parent's ``childController`` and removes its element
   (plain jQuery ``remove()``). If a child's ``remove()`` or this
   controller's ``onRemove()`` returns ``false``, it stops and returns
   ``false``. Normally called through ``safeRemove()``, ``safeEmpty()`` or
   ``safeReplace()``.

After ``reload()``, ``reconcile()`` and the rendering of ``<this.*>``
placeholders, ``childController`` is rebuilt from the DOM: it contains the
controllers whose closest enclosing controller element is this controller.

Built-in controllers in ``sdc_tools``
-------------------------------------

The ``sdc_tools`` app ships a small set of reusable controllers. They are thin
building blocks on top of ``AbstractSDC`` and cover the most common page
patterns in an SDC application.

Overview
^^^^^^^^

``sdc-navigator``
   Main controller router. It manages the active controller path, browser
   history, breadcrumbs, menu activation, modal navigation, and nested detail
   containers.

``sdc-navigation-client``
   Base class for pages that are loaded through ``sdc-navigator``. It reports
   itself back to the navigator through the ``navLoaded`` event and exposes the
   current navigator and active controller path.

``sdc-list-view``
   Renders a model list view from a queryset and refreshes itself after model
   create, update, or delete events.

``sdc-detail-view``
   Loads a single model instance and renders its detail view. It also refreshes
   automatically when that instance updates.

``sdc-search-view``
   Wraps a search form and optional paging controls. It delegates the actual
   filtering to the parent controller through ``onSearch(form)``.

``sdc-model-form``
   Creates or edits a model through the generated SDC form pipeline. It can
   autosave, stay on the edit page, reset after save, or redirect to another
   controller.

``sdc-auto-submit``
   Adds AJAX form submission behavior to forms with the ``.ajax-form`` class.
   Success and error messages are emitted through the global alert messenger.

``sdc-alert-messenger``
   Displays short-lived global status or error messages in response to the
   ``pushMsg`` and ``pushErrorMsg`` runtime events.

``sdc-search-select``
   Searchable single- or multi-select component. It can work with static option
   markup or a model-backed option list.

``sdc-update-on-change``
   Reusable mixin that debounces change handling for elements marked with the
   ``.timer-change`` class.

``sdc-error`` and ``sdc-dummy``
   Minimal utility controllers for fallback and placeholder content.

``sdc-ai-assistant``
   Chat panel of the AI assistant: answers questions about the site and opens
   views, reads the page, fills forms and reads SdcModel records for the user.
   See :doc:`ai_assistant`.

Navigator pattern
^^^^^^^^^^^^^^^^^

``sdc-navigator`` is the runtime entry point for controller-based page
navigation. It listens to global events such as ``goTo``,
``onNavigateToController``, ``navigateToPage``, ``changeMenu``, ``navLoaded``,
``login``, and ``logout``.

Typical shell markup:

.. code-block:: html

   <sdc-navigator data-default-controller="dashboard">
     <nav>
       <a class="navigation-links" href="/dashboard">Dashboard</a>
       <a class="navigation-links" href="./catalog">Catalog</a>
     </nav>
     <div class="sdc_detail_view"></div>
   </sdc-navigator>

Important conventions:

- The main render target must contain a ``.sdc_detail_view`` element.
- Links handled by the navigator use the ``navigation-links`` class.
- Relative controller paths use ``.``, ``..``, and ``*`` segments.
- Controller arguments are appended after ``~&``, for example
  ``/~catalog~detail~&model=Book&pk=7``.
- When the navigator loads a target controller named ``catalog``, it injects a
  custom element named ``<catalog_sdc-navigation-client>``. The suffix applies
  ``sdc-navigation-client`` as a mixin, so page controllers get its behavior
  without extending ``SdcNavigationClientController``. Extend it only if you
  want to override its methods, such as ``controller_name()``.

The navigator keeps browser history in sync with the controller path and
rebuilds breadcrumbs from the loaded page controllers by calling each page
controller's ``controller_name()`` method.

Page controllers with ``sdc-navigation-client``
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Use ``SdcNavigationClientController`` as the base for controllers that live
inside the navigator. Its main job is to confirm that the page finished loading
and to provide access back to the current navigator instance.

Example:

.. code-block:: javascript

   import {SdcNavigationClientController} from "#lib/sdc_tools/controller/sdc_navigation_client/sdc_navigation_client.js";

   export class CatalogController extends SdcNavigationClientController {
     constructor() {
       super();
       this.menu_id = 2;
     }

     controller_name() {
       return "Catalog";
     }
   }

After ``willShow()``, the base class triggers ``navLoaded`` and ``changeMenu``.
That is how the navigator knows which controller is active and which menu group
to highlight.

List, detail, and search controllers
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

``sdc-list-view`` reads a model name or a queryset source from ``this.params``
in ``onLoad()`` and renders ``model.listView()`` into ``.list-container``.

.. code-block:: html

   <sdc-list-view data-model="Book"></sdc-list-view>

Supported parameters (``data-model``, ``data-filter``, ``data-on-update``,
``data-prepare-updated-list``):

- ``model``: model name or preconfigured model/query source
- ``filter``: plain object or callback returning a filter object
- ``onUpdate``: callback invoked after the underlying queryset refreshes
- ``prepareUpdatedList``: callback ``($newList, $currentList)`` invoked with the
  freshly rendered list before it is reconciled into the page

``sdc-detail-view`` loads exactly one model instance and requires both
``data-model`` and ``data-pk`` when the controller was not initialized with a
model object directly.

.. code-block:: html

   <sdc-detail-view data-model="Book" data-pk="7"></sdc-detail-view>

``sdc-search-view`` is meant to be nested inside a parent controller such as
``sdc-list-view``. It wraps the search form, normalizes field values into a
detached form instance, and then calls ``this._parentController.onSearch(form)``.

Minimal example:

.. code-block:: html

   <sdc-search-view data-range-size="10"
                    data-range-start="1"
                    data-range-end="10"
                    data-total-count="42">
     {% csrf_token %}
     {% include "elements/inline_form.html" with form=search_form %}
   </sdc-search-view>

To participate in automatic updates, searchable form inputs should use the
``timer-change`` class. ``sdc-search-view`` is registered with the
``sdc-update-on-change`` mixin, so typing pauses trigger ``onChange()`` after a
short debounce.

Model form workflow
^^^^^^^^^^^^^^^^^^^

``sdc-model-form`` wraps the standard generated form flow for SDC models. It
supports both create and edit modes:

- Edit mode is selected when ``pk`` is present or when the passed model already
  has a primary key.
- Create mode is selected when no ``pk`` is provided.
- Named forms are supported through the ``form_name`` argument.

Common parameters, read from ``this.params``. Pass them as ``data-*``
attributes with the names written exactly as below. Multi-word names use an
underscore (``data-form_header``, not ``data-form-header``), because jQuery
turns dashed attribute names into camelCase keys, which the form does not read:

- ``model``: model name or a model instance
- ``pk``: primary key for edit mode
- ``next``: controller path to navigate to after a successful save
- ``filter``: queryset filter passed to ``querySet()``
- ``on_update`` and ``on_error``: optional callbacks
- ``form_header`` and ``button_text``: UI labels
- ``form_name``: generated named form variant
- ``reset_on_save``: clear form after create
- ``editing_after_save``: convert create form into edit mode after save
- ``auto_save``: default ``true``. Only affects edit mode with a named form
  (``form_name``): if ``true``, changes are submitted automatically; if
  ``false``, the form is submitted with a save button. Plain edit mode (without
  ``form_name``) always submits on change.

Example:

.. code-block:: html

   <sdc-model-form
       data-model="Book"
       data-next=".."
       data-form_header="Create Book"
       data-reset_on_save="true">
   </sdc-model-form>

When autosave is disabled for edit mode, the controller renders an explicit
submit button. On successful save it can stay on the current page, reset, or
emit ``goTo`` for the configured next controller path.

Feedback and helper controllers
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

``sdc-auto-submit`` intercepts submits from ``.ajax-form`` elements and routes
them through ``submitForm(form)``. It clears field errors on success, maps
server-rendered error HTML back into the form on failure, and emits either
``pushMsg`` or ``pushErrorMsg``.

``sdc-alert-messenger`` listens for those two events globally and appends a
temporary message row into ``.alert_msg_container``. Messages disappear
automatically after two seconds.

``sdc-search-select`` provides a reusable searchable selector. Its main
configuration options are:

- ``name``: submitted field name
- ``required``: if true, single-select values cannot be removed
- ``value``: initial selected values
- ``modelName``: optional model used to fetch options dynamically
- ``multiple``: enables multi-select mode
- ``ids``: optional ``pk__in`` restriction for model-backed options

The controller stores the chosen values in hidden inputs with the
``timer-change`` class, so it integrates naturally with ``sdc-update-on-change``
and search or autosave forms.
