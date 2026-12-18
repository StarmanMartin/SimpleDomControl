# Simple Dom Control (SDC)

SDC is a Django framework that combines elements of the MVC (Model-View-Controller) and MVT (Model-View-Template) patterns. Its goal is simple and efficient web development. The name "SDC" stands for "Simple DOM Control": it controls and updates the Document Object Model (DOM) of dynamic pages from server-rendered fragments.

For detailed docs go to [rtd](https://simpledomcontrol.readthedocs.io/en/latest/).

## How it works

- **Every UI element is a controller pair.** A server-side `SDCView` (Python) renders an HTML fragment and exposes methods; a client-side `AbstractSDC` subclass (JavaScript) loads that fragment, binds events and manages child controllers. Both share a name: the controller `BorrowBtn` is placed in a page as `<borrow-btn>`.
- **Custom tags are the glue.** The client runtime scans the DOM for registered tags, creates the matching controllers, fetches their HTML from the server and repeats this for nested tags.
- **The server stays authoritative.** HTML, forms, validation and permissions are produced on the server. The client orchestrates fragments and reconciles the DOM.
- **Three channels connect both sides:** HTTP for fragments and API calls, a WebSocket for `serverCall()` (calling a server method of the controller from JavaScript, with progress updates), and a WebSocket that keeps `SdcModel`s in sync with the client's `SdcQuerySet`s (create, update and delete are pushed to every subscribed client).
- **Everything is generated.** Management commands (`sdc_init`, `sdc_cc`, `sdc_new_model`, …) scaffold the Python, JavaScript, SCSS, HTML and test files of a controller or model and keep URL routing and the asset build in sync.

SDC can also describe your UI for AI agents (`manage.py sdc_teach` writes a skill file), offers a REST API and an MCP endpoint for your models (authenticated with API tokens), and ships an optional AI assistant (`<sdc-ai-assistant>`, `pip install "simpledomcontrol[ai]"`) that helps users to use your site.

## Quick start

```bash
pip install simpledomcontrol
# add 'sdc_core' to INSTALLED_APPS of your Django project, then:
python manage.py sdc_init
cd Assets && npm install && cd ..
python manage.py sdc_cc -a <app> -c <controller_name>
```

## Why SDC for research tools

Many research tools (electronic lab notebooks, sample registries, data catalogues, curation and instrument-configuration tools) are web applications built by small teams of domain experts. The common architecture, a single-page application (React, Vue, Angular) on top of a separate REST API, duplicates validation, state and permission logic in two code bases and two languages. For a small team this is costly to maintain, and every duplicated permission check is a possible security defect. SDC is designed to avoid this.

### Advantages

- **One authority, one language for the logic.** Django renders the HTML, forms, validation and permissions. The JavaScript side only loads fragments, binds events and reconciles the DOM, so business rules are written once, in Python.
- **Scientific Python next to the UI.** A button calls `this.serverCall('analyse', args)`; the server runs `def analyse(self, channel, **kwargs)` on the controller's view (sync, `async def` or a streaming generator) and can use any Python library (NumPy, pandas, RDKit, instrument drivers, …) directly, without designing an API endpoint first. Long computations report progress with `send_progress(channel, data)`, and the client can set a timeout.
- **Live, shared data without extra code.** Every `SdcModel` is mirrored on the client as an `SdcQuerySet`. When one user (or an instrument script, or an agent over the API) changes a record, all open pages that subscribe to it are updated through Django signals and Channels. Forms bind two-way to client models; file fields upload in chunks.
- **Deny-by-default access, enforced in one place.** A model is invisible until its `is_authorised(user, action, obj)` and `get_queryset(user, action, obj)` hooks allow it. The browser WebSockets, the REST API and the MCP endpoint all go through the same `model_actions` layer, so the rules cannot drift between channels.
- **Machine access for free.** Every `SdcModel` is also a REST resource with an OpenAPI description derived from its forms (`manage.py sdc_open_api`), and, when enabled, an MCP endpoint (`/sdc_mcp/`) for AI agents. Both use API tokens that are hashed, expire, can be revoked and can only *narrow* the owner's rights (e.g. `model:Sample:read`). Scripts, pipelines, other lab systems and agents use the same data with the same permissions as the web UI.
- **Little boilerplate, enforced structure.** Generators create and register each controller or model with its Python view, URL, JavaScript, SCSS, HTML template and test. Every element has a predictable name and set of files (`<sample-table>` ↔ `SampleTable`), which keeps a project maintainable when students and postdocs come and go.
- **Batteries for typical research UIs.** `sdc_tools` provides navigation (single-page navigation with history), list, detail, search/filter/sort and model-form controllers; `sdc_user` provides login, registration, e-mail confirmation, password flows and API-token management.
- **Built for AI-assisted development.** `sdc_init` installs an agent kit (`AGENTS.md`, `CLAUDE.md`, task skills) and `manage.py sdc_agent` (`overview`, `where`, `check`, `new-controller`, `new-model`, `test`, `build`) gives coding agents short, deterministic answers. SimpleDomControlMCP exposes the same workflows as an MCP server. Model docstrings and controller JSDoc become skill files (`manage.py sdc_teach`) read by coding agents, the MCP `describe` tool and the in-app assistant.
- **Help for end users, under institutional control.** The optional `<sdc-ai-assistant>` reads the page, navigates and fills forms (it never submits) with the user's own rights. It works with Claude or any OpenAI-compatible endpoint, including self-hosted models (e.g. Ollama), so research data can stay within the institution.
- **Testable and open.** Server code is tested with pytest; client controllers with Jest against a live Django test server (`sdc_cc` creates a test stub for each controller). MIT license, Django ecosystem (admin, ORM, migrations, any database Django supports).

### Comparison with other approaches

| Approach | Where SDC differs |
|---|---|
| SPA (React/Vue/Angular) + Django REST Framework | No second code base and no duplicated validation/permissions; the REST API and OpenAPI come from the same models and forms instead of hand-written serializers and views. |
| Plain Django templates | Adds nested client controllers, live model sync, server calls from JavaScript, single-page navigation, REST/MCP access and API tokens. |
| htmx / Hotwire / Unpoly | Same server-rendered philosophy; SDC adds named controller pairs with a JavaScript lifecycle, permission-checked live model sync, generated wiring and a REST/MCP API for the same models. |
| Phoenix LiveView, Laravel Livewire, django-unicorn | Similar server-driven interactivity; SDC stays in Python/Django and adds the generated controller pairs, live models, scoped API tokens and AI support from the same declarations. |
| Streamlit, Dash, Panel | Those are fast for single-user dashboards and notebooks-to-apps. SDC fits multi-user applications with accounts, permissions, persistent relational data, forms and APIs. |

### Evidence

- **Research use.** SDC underlies ELN Data Bridge, which links electronic lab notebooks (Starman et al., *J. Cheminform.* 2025, 17, 86, [doi:10.1186/s13321-025-01024-1](https://doi.org/10.1186/s13321-025-01024-1)), and ShuttleBuilder, which configures instrument-data transfer in a published FAIR cyclic-voltammetry workflow (Herrmann et al., *Chem. Sci.* 2025, 16, 4430–4441, [doi:10.1039/D4SC08620A](https://doi.org/10.1039/D4SC08620A)).
- **Coding-agent benchmark** (exploratory: one model, Claude Code, 6 small tasks × 3 runs). With the agent kit, cost fell by about half at 18/18 passed checks. On the same six goals, SDC with the kit was cheaper and faster than plain Django in total (3.71 vs 4.18 USD, 518 vs 777 s). The gain was largest where SDC has the feature built in (MCP access: plain-Django agents wrote a 10–15-file app); plain Django was cheaper for a simple server-rendered list and small edits. The harness is in `scripts/agent_bench/`.

### When SDC is not the right choice

- Static sites, or single-user data exploration where a notebook, Streamlit or Dash is enough.
- Teams that already maintain a large SPA front end and want to keep it.
- Deployments that cannot run an ASGI server: WebSockets need Django Channels (daphne/ASGI) and, in production, Redis.
- Highly custom client-side rendering (e.g. heavy canvas/WebGL editors) — possible inside a controller, but SDC's benefits are in forms, lists, data and permissions.

## The SDC projects

SDC consists of four projects that are developed and released together:

| Project | What it is | Distribution |
|---|---|---|
| [SimpleDomControl](https://github.com/StarmanMartin/SimpleDomControl) (this repository) | The server framework for Django: `sdc_core` (views, models, WebSocket consumers, REST/MCP API, management commands) and the bundled apps `sdc_tools` (generic UI controllers) and `sdc_user` (authentication and registration). | PyPI: `simpledomcontrol` |
| [SimpleDomControlClient](https://github.com/StarmanMartin/SimpleDomControlClient) | The JavaScript client runtime: controller lifecycle, DOM reconciliation, event delegation, `serverCall` and the live model layer. Requires jQuery and lodash. | npm: `sdc_client` |
| [SimpleDomControlMCP](https://github.com/StarmanMartin/SimpleDomControlMCP) | A local MCP server (`sdc-mcp`) for AI coding agents working on an SDC project: discovery, scaffolding of controllers and models, migrations, checks, tests, builds and a one-call `verify`. | wheel, install with `uv tool install` |
| [SimpleDomControlIntelij](https://github.com/StarmanMartin/SimpleDomControlIntelij) | A PyCharm/IntelliJ plugin with an "SDC" tool window that lists the models and controllers of the open project and opens their files. | plugin zip (GitHub releases) |

The server and the client are released in lockstep with the same version number; the MCP server follows the same version.
