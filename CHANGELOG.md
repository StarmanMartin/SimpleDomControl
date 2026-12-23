# Changelog

Changes of the Python package `SimpleDomControl`. Changes of the JavaScript
runtime are listed in the
[sdc_client changelog](https://github.com/StarmanMartin/SimpleDomControlClient/blob/main/CHANGELOG.md).
The server and the client are released with the same version number.

## 0.175.1

No changes of the Python package; released in lockstep with `sdc_client` 0.175.1 (`reconcile()` keeps the focus of a
field in a live-updated list and no longer empties a list when its first row is deleted).

## 0.175.0

### Added
- `SdcManager` (`sdc_core.sdc_extentions.models`): `update(..., sdc_notify=True)` and `aupdate(..., sdc_notify=True)`
  send `on_update` for each matched row to the connected clients after the commit. Without the parameter nothing
  changes. `sdc_new_model` generates `objects = SdcManager()`; add this line to existing models to use it.
  The `sdc-model` agent skill (also the MCP server's `sdc://guidance/models`) describes it; update installed kits
  with `sdc_agent kit update`.
- `sdc-list-view`: optional `prepareUpdatedList($newList, $currentList)` parameter, called with the freshly rendered
  list before it is reconciled into the page.

### Changed
- `sdc_new_model --field`: `sdc_notify` is a reserved field name.

## 0.174.0

### Added
- `__ne` (not equal) lookup for every model field (`sdc_core/lookups.py`): `field__ne=value` filters with SQL
  `<>` in client querysets, the REST API (`?status__ne=draft`), the MCP `model_load` tool and server code. On a
  relation it compares the related primary key (`author__ne=3`). Like SQL, it never matches `NULL`; combine it
  with `__isnull` for empty fields. The `sdc-model` and `sdc-api-mcp` agent skills and the MCP tool descriptions
  show it.

## 0.173.0

### Added
- `sdc_get_controller_infos --libs` also lists the controllers of installed SDC libraries (`sdc_tools`, `sdc_user`,
  …) from their package sources; `sdc_agent overview --json` has a `mixins` list (all tags usable as mixin).
- `send_progress(channel, data)` in `sdc_core.sdc_extentions.response`: a server method reports progress to the
  client's `serverCall(name, args, {onProgress})` (new WebSocket message `{"type": "sdc_progress", "id", "data"}`;
  over HTTP collected and sent with the result as `_sdc_progress`). `await` it in `async def` methods. The client
  also gets a `timeout` option. Server and client must be updated together (sdc_client of the same version).

### Fixed
- `sdc_cc -m`: the controllers of installed libraries (e.g. `sdc_auto_submit`, `sdc_login`) can be selected as
  mixins again. Their `Assets/libs/<app>` link points to the bundle, which has no controller sources, so they were
  missing from the choice and silently dropped from `-m`. Unknown names in `-m` are now an error instead of being
  dropped.
- Server calls over the WebSocket (`SDCConsumer`) run as one task each: a long call no longer blocks the later
  calls of the same page, and calls still running are cancelled when the socket closes.
- Sync server methods get their own worker thread per call. Before, all sync server calls of the process shared
  one thread, so a slow call on one page delayed server calls on every other page.
- Generator server methods: the first `yield` is the result, the rest runs after it was sent, in a worker thread
  (ORM access works; before, it ran on the event loop and failed with `SynchronousOnlyOperation`). Over HTTP the
  first value is returned too (before, the response failed to serialize); the rest runs before the response is
  sent. `async def` generators work on both transports. Errors after the result are logged.

### Changed
- Because sync server calls now run in their own thread, they use their own database connection. Tests that call
  server methods over the WebSocket (`WebsocketCommunicator`) and write to the database must use Django's
  `TransactionTestCase`: in a `TestCase` the test transaction keeps the tables locked (SQLite: "database table is
  locked").
- Agent kit (`sdc-controller` skill): long server calls — `send_progress`, `serverCall(name, args, {onProgress,
  timeout})` and generator methods that answer early.

## 0.172.0

### Added
- `sdc_new_model --field NAME:TYPE[?][:ARG]` (repeatable) and `--access none|authenticated|all`, also on
  `sdc_agent new-model`: the generator writes the model fields (`char`, `text`, `int`/`float` with a `min..max`
  range as validators, `bool`, `date`, `datetime`, `email`, `fk:<Model>`; `?` = optional) and the
  `is_authorised` rule, so a simple model needs no hand edits before `makemigrations`. The agent kit documents
  both options.

### Changed
- Agent benchmark (`scripts/agent_bench`, development only): `run --condition kit,mcp` runs several conditions
  alternately (per run and task, in alternating order) and defaults to 5 runs per task. Every result line records
  the Claude Code version and the models used. With `--transcripts` it records the time of every tool call and
  `metrics`: model calls, start context, `ToolSearch` calls, MCP tool calls, `manage.py` commands in the shell,
  failed tool calls and the seconds spent in MCP tools. `summarize` reports these metrics per condition (computed
  from the transcripts for older results) and the differences to `--reference` with a bootstrap 95 % interval;
  `analyze` groups by task and condition.
- Agent benchmark: three held-out tasks (`author_books`: a controller with a tag argument, `book_year`: a new
  field with a range on an existing model, `staff_authors`: permissions per action), not used to tune the agent
  kit or the MCP server. `run` and `selftest` take `--set design|held-out|all` (`run` default: design), and
  `summarize` reports the differences for the design tasks, the held-out tasks and all tasks separately.

## 0.171.2

### Added
- Agent benchmark (`scripts/agent_bench`, development only): `bench.py run --condition mcp` runs the agent on the
  project without the agent kit, with the SimpleDomControlMCP server connected over stdio (`--mcp-checkout`,
  `--mcp-timeout`); result lines record `mcp_version`.

## 0.171.1

### Fixed
- MCP / REST: `model_load` and `model_get` accept the primary key in `fields` (also as `id` when the key field has
  another name and the model has no field called `id`).
- `sdc_teach`: auto-created primary keys are no longer listed among a model's fields (the Data models section says
  that every record carries its key as `id`, `pk` in MCP/REST records); primary keys the client sets, e.g.
  `CharField(primary_key=True)`, stay listed. The bundled apps' `SDC_SKILL.json` files are updated accordingly.

## 0.171.0

### Added
- `sdc_eval_ai --agent mcp` evaluates an AI model that uses the MCP endpoint, without a browser: an API token per
  role (task key `privileges`, default `--mcp-privileges`), the server instructions as system prompt, the tools of
  `tools/list` plus `resources_list` / `resources_read`, simulated confirmations (`--confirm`) before tools that may
  change data, `--max-turns`, the conditions `full` / `none` and `--model oracle` to replay the `reference` steps as
  tool calls. New checks: `records` (ORM filters, count and field values in the database), `tools_used`,
  `tools_not_used` and `max_tool_errors`; new task keys `privileges` and `agent` (tasks of the other agent are
  skipped). Token secrets never appear in results or logs. See "Evaluating an MCP agent" in the MCP docs.

## 0.170.0

### Added
- MCP: `SDC_MCP['instructions_extra']` appends the application's own text to the server instructions (e.g. a workflow
  recipe), and `SDC_MCP['resources']` serves the application's files as resources `sdc://app/<name>` (listed in
  `resources/list` and named in the instructions; clients can only read the configured names).
  Files that are not UTF-8 text are served as base64 `blob` contents (`application/octet-stream` without a
  configured or guessable type).

## 0.169.0

### Security
- Client filters (websocket `model_query`, REST, MCP `model_load`) may no longer follow relations: a key may use the
  model's own fields with transforms and one lookup, a forward relation's primary key or a lookup of the relation
  itself, or a one-hop path listed in the new `SdcMeta.filter_relations`. Reverse relations are never filterable.
  Before, only the first segment of a key was checked, so a filter on a user's own rows could follow relations into
  other users' records and read hidden values (e.g. tokens) character by character through `__startswith`.
  **Breaking** for clients that filter through relations: list the needed paths in `SdcMeta.filter_relations`.

## 0.168.0

### Added
- Model forms with `sdc_pass_user = True` are built with `user=`: the user who loads or submits them over the
  websocket, the REST API or MCP (`None` when only a schema is generated). Forms can use it to limit the choices of
  related fields to the user's own records. `get_queryset()` does not cover these choices, so before this a user
  could link a new record to another user's record by sending its id. New: `sdc_extentions.models.make_form`.

## 0.167.1

### Fixed
- Jest in projects: `sdc_tools` and `sdc_user` ship `Assets/src/package.json` and `Assets/bin/package.json` with
  `{"type": "module"}`. Their JavaScript is loaded from the Python environment, outside the project, where Node
  found no `package.json` and treated the files as CommonJS ("Cannot use import statement outside a module").
- Project template: the jest config maps `sdc_client` to the project's `node_modules/sdc_client`, so the library
  files in the Python environment resolve the same client as the project. Existing projects add
  `"moduleNameMapper": {"^sdc_client$": "<rootDir>/node_modules/sdc_client"}` to `jest` in their `package.json`.

## 0.167.0

### Added
- MCP: applications can add their own tools with `SDC_MCP['tools']` (dotted paths to `sdc_core.mcp.app_tools.McpTool`
  instances, lists of them or functions returning them), for data that is not a model, such as records fetched
  live from another server. A client sees a tool only if its token has all of the tool's privileges. Arguments are
  checked against the tool's input schema (now also `number` and `boolean`); unexpected exceptions are logged and
  answered with a generic error, so no internal detail reaches the client. Annotations default to the most careful
  hints.
- API tokens: application privileges (`SDC_API_TOKENS['app_privileges']`, names like `eln:read`) with a
  description and the presets that include them (default: only `full`). `model:*:…` never includes them. The token
  form of `sdc_user` lists them; `sdc_tokens`, `sdc_mcp_config`, login tokens and tokens created without privileges
  take them into account. New: `api_tokens.app_privileges()`, `presets()`, `full_access()`, `Grant.has()`.

## 0.166.0

### Changed
- AI click safety uses explicit declarations rather than automatically trusting bundled or inherited methods.
  Mutations, submission helpers and wrappers that delegate to application code require approval by default.
  Inline click handlers and destructive labels ask even with a method allowlist; an explicit
  `data-ai-click="safe"` can opt in. Confirmation on an ancestor overrides safe descendants.
- AI assistant: the `click` guard asks the user before every element that runs code whose effect it cannot know,
  not only before buttons whose text looks like delete, save, send or logout. Without asking it clicks SDC links,
  `sdc_click` handlers listed in every matching controller's
  `static aiSafeActions`, and elements marked `data-ai-click="safe"` (on the element or an ancestor);
  `data-ai-click="confirm"` always asks. In an evaluation of a research application the assistant had clicked
  "Run now" (a real synchronisation) and a lock button behind a tooltip without asking.
- `<sdc-search-view>` marks its "Prev"/"Next" buttons safe. Search-select handlers require approval by default.

### Fixed
- AI assistant: Bootstrap toggle and dismiss attributes no longer bypass confirmation; harmless controls need
  `data-ai-click="safe"`. Safe action declarations are checked on every matching parent controller handler.
- Generated model list/detail templates (and the `SdcUser` list/details) mark the delete modal's open and close
  buttons `data-ai-click="safe"`; the "Remove" button still asks.

## 0.165.1

### Fixed
- `sdc-detail-view`, `sdc-list-view` and `sdc-model-form` show `sdc-error 403` (with the server's message) when the
  server refuses their model, instead of loading forever (detail view), staying empty (list) or falling back to a
  create form that never loads (form). The new `modelErrorElement(err)` of `sdc_error.js` builds that element.
  `sdc-model-form.controller_name()` no longer fails without a model.
- `sdc_teach`: a page load the server refuses for a role (error view 401/403, or a model socket answering
  "403 Not allowed!") is that route's result for the role ("error view for anonymous"), not a crawl error; the
  console and page errors of such a load are kept under `refused` in `SDC_SKILL.data.json`. "Errors observed while
  crawling" shows only the first line of each error (at most 300 characters); stack traces stay in the data file.
- Needs `sdc_client` 0.165.1 (refused model connections reach `cbReject`).

## 0.165.0

### Added
- `sdc_agent where` takes several names and `--show`, which also prints the project code of the controllers and
  models (view class, template, JS, SCSS; model and form classes; the imports of each Python file; parts over
  120 lines are cut). `sdc_agent new-controller` / `new-model` print the generated code the same way. The agent kit
  (`AGENTS.md`, skills `sdc-controller` / `sdc-model`) asks agents to read the skill and the code in one step: the
  agent benchmark showed that SDC agents need more model calls than plain-Django agents, not more project code.
- Skill `sdc-controller`: section "After `new-controller`" — the generated pair works as it is (a server-rendered
  page needs no JS change), what the second argument of `app.register` means, that the template is edited in
  `templates/<app>/sdc/` and not through the link next to the JS.

### Changed
- `sdc_agent new-controller` no longer lists the git-ignored template link that `sdc_cc` puts next to the JS, and
  `sdc_cc` no longer prints Django's system check warnings of its URL lookup.
- The JS controller that `sdc_cc` generates is half as long (888 instead of 1730 characters): the commented-out
  options (`contentReload`, `load_async`, `this.events`) and the lifecycle hooks are one line each. The event example
  uses a plain `function` instead of an arrow function.

## 0.164.0

### Added
- `manage.py sdc_agent` for AI coding agents and scripts (never asks for input, paths relative to the project,
  short output): `overview` (apps, controllers and models, one line each), `where <tag|Model>` (every file of a
  controller pair or model), `check` (consistency problems with their fix: missing organizer import, wrong
  `contentUrl`, missing template or registration, arrow functions as event handlers in the constructor, broken form
  paths, missing documentation; exit code 1 on problems), `new-controller` / `new-model` (wrappers of `sdc_cc` /
  `sdc_new_model` that list the created and changed files and the next steps), `test` / `build` (run Django or Jest
  tests or the asset build and print only the summary and the failures; full log in `.sdc_agent/logs/`).

- Agent kit for AI coding agents: `sdc_init` writes `AGENTS.md` (≈ 800 tokens: how SDC projects are built, the
  `sdc_agent` commands, rules, a generated block with the project's apps and models), `CLAUDE.md` (`@AGENTS.md`)
  and five skills in `.claude/skills/` (`sdc-controller`, `sdc-model`, `sdc-api-mcp`, `sdc-testing`,
  `sdc-ai-knowledge`) that agents load only when a task needs them. `manage.py sdc_agent kit install|update|check`
  installs, refreshes (edited files are kept) and checks it; `sdc_agent check` warns when it is outdated;
  `sdc_init --no-agent-kit` skips it. Existing `AGENTS.md` / `CLAUDE.md` files are kept and extended.

- Field selection: MCP `model_load` / `model_get` take `fields`, the REST API `?_fields=a,b`; only these fields
  of each record are returned (unknown or hidden names are refused).
- `SDC_MCP['instructions']`: `'models'` (new default), `'index'` (the previous behaviour) or `'none'`.

### Fixed
- `sdc_new_model` added none of the imports the generated model needs (`AbstractSearchForm`, `render_to_string`,
  `handle_search_form`) when `models.py` already imported `SdcModel`, so the app failed with a `NameError`; each
  missing import is now added.

### Changed
- `sdc_agent test --js` and `sdc_agent build` report "not run: no node_modules" instead of failing.
- MCP server instructions carry only the exposed data models of the `sdc_teach` index instead of the whole index
  with URL guide and views (≈ 80 % shorter for the test project); `describe` refuses models that are not exposed.
- `sdc_cc`, `sdc_new_model` and `sdc_init` do not wait for input outside a terminal: a missing argument fails with
  the flag to pass (`sdc_cc` without `-m` uses no mixins, `sdc_init` answers *no* unless `-y`).
- `manage.py` no longer rewrites `Assets/.sdc_env` and `Assets/.sdc_python_env` on every start: missing keys are
  appended (comments stay), the Python path is only written when the recorded interpreter does not exist, and the
  files are looked up in `BASE_DIR` instead of the current directory.
- Generated `.gitignore` files ignore `/.sdc_agent/`.

## 0.163.0

### Added
- API tokens for the REST API (`sdc_core.ApiToken`, new migration `sdc_core.0001_initial`): users list, create and
  revoke their tokens in `<sdc-api-tokens>` (linked from `<sdc-user-nav-btn>`), over the API
  (`sdc_api/tokens/`, `sdc_api/tokens/current/`, `sdc_api/tokens/<id>/`) or with `manage.py sdc_tokens`; admins
  in the Django admin. Only a SHA-256 hash is stored; the token is shown once. Tokens expire
  (`SDC_API_TOKENS`: `max_lifetime_days`, `default_lifetime_days`), revoking a token also revokes the tokens it
  created.
- Privileges per token: `model:<Model>:read|write|delete` (or `model:*:…` for all models), `account:read`,
  `account:write`, `account:tokens`. A token never has more rights than its user; a missing privilege is
  answered with 403 and `WWW-Authenticate: Bearer error="insufficient_scope"`.
- `sdc_api/account/`: read (`GET`) and change (`PATCH`) the own user record; password, e-mail and username cannot
  be changed with a token.
- `sdc_core/api_urls.py` with all REST routes; new projects include it with
  `path('sdc_api/', include('sdc_core.api_urls'))`.
- MCP endpoint `sdc_mcp/` (`sdc_core/mcp/`, off until `SDC_MCP['enabled'] = True`): AI clients such as Claude Code
  connect with an API token (`claude mcp add --transport http <name> https://<host>/sdc_mcp/ --header
  "Authorization: Bearer sdc_…"`). Read-only tools `model_load` (filters, `limit`, `total`), `model_get`,
  `account_get` and, with `sdc_teach` skill data, `describe`; the server instructions carry the skill index.
  Resources: the skill file, the apps' `SDC_SKILL.json` and the OpenAPI description. The tools a client sees
  follow its token's privileges and `SDC_MCP['models']`; `SdcMeta.mcp = False` hides a model. Streamable HTTP
  transport (stateless, JSON responses, protocol versions 2025-03-26 to 2025-11-25), no new dependency.
- MCP write tools: `<model>_create` and `<model>_update` (`model:<Model>:write`), `<model>_delete`
  (`model:<Model>:delete`) and `account_update` (`account:write`; never password, e-mail or username). Their input
  schemas come from the model's `create_form` / `edit_form` (the same as in the OpenAPI description), the forms
  validate the values and their errors go back to the client per field. Updates are partial. File fields cannot
  be set over MCP; models whose create form needs a file get no create tool. Update and delete tools are marked
  `destructiveHint`, so clients ask before they run them.
- `manage.py sdc_mcp_config`: prints a `claude mcp add` command and an `.mcp.json` entry for the MCP endpoint;
  `--user` also creates the token.
- Documentation: new page *MCP endpoint* (`docs/mcp.rst`); *REST API* rewritten for API tokens and privileges;
  `sdc_tokens`, `sdc_mcp_config`, `SDC_API_TOKENS`, `SDC_MCP` and `<sdc-api-tokens>` documented.

### Changed
- **Breaking for API clients:** `POST sdc_api/login/` returns a login token (`access_token`, `token_id`,
  `expires_at`, `privileges`; valid for `SDC_API_TOKENS['login_lifetime_seconds']`) instead of JWTs; there is no
  `refresh_token` any more – log in again or use a personal token. The body may narrow the token with
  `privileges` and name it with `name`.
- The OpenAPI description (`sdc_open_api`) documents the token endpoints, the account endpoint and the privilege of
  every operation.

### Deprecated
- JSON web tokens of earlier versions are still accepted for one release (full rights of the user, answered with a
  `Deprecation: true` header), also the refresh flow (`GET sdc_api/login/` with a refresh JWT returns a login
  token). Switch it off with `SDC_API_TOKENS['accept_jwt'] = False`; `JWT` and `jwt_utils` will be removed.

### Upgrade
- Run `python manage.py migrate`.
- Existing projects route `sdc_api/` with three explicit paths: replace them with
  `path('sdc_api/', include('sdc_core.api_urls'))` to get the token and account endpoints (the old routes keep
  working for login and the models). SdcModels named `Login`, `Tokens` or `Account` are not reachable through the
  REST API.
- For MCP add `path('sdc_mcp/', include('sdc_core.mcp.urls'))` and set `SDC_MCP = {'enabled': True}`.

## 0.162.0

### Changed
- App bundles (`gulp bundle`) are ES modules. The npm packages an app lists in `<app>/Assets/sdc_app.json`
  (`peerDependencies`) stay imports and are installed by the project, so large libraries shared by several apps
  are built once; everything else is still compiled into the bundle. `sdc_tools` and `sdc_user` ship an
  `sdc_app.json` (sdc_client, jquery, lodash, bootstrap). Fixes externals that pointed at non-existent globals
  (e.g. `jquery`). Older plain-script bundles keep working (`window.sdc_client`). Needs sdc_client with
  `check_dependencies` (same release). See *Reusable apps and their npm packages* in the build docs.

## 0.161.0

### Changed
- AI assistant: the system prompt and the `navigate` tool ask for the full path of a view, with all views in front
  of it (`/~dashboard~settings`, not `/~settings`).

- Content protocol: a `_method=content` request is answered with JSON `{"html": ..., "data": ...}` instead of the
  bare HTML fragment. `get_content()` may now return `(html, data)` – `html` an `HttpResponse` or `str`, `data`
  anything JSON serialisable – and the client hands `data` to the controller (`onLoad(html, data)`,
  `this.contentData`). Returning only `render(...)` keeps working (`data` is `{}`); redirects, error and
  JSON/streaming responses are sent unchanged. `sdc_cc` generates `return render(...), {}`.
  Protocol change: requires `sdc_client` 0.161.0 (older clients cannot read the JSON answer).

### Added
- AI assistant: the panel remembers the URL at which the model last saw the page; a prompt sent after the user
  navigated elsewhere carries `page_changed_to`, and the consumer adds a note asking the model to read the page
  again (`AI_PAGE_CHANGED_NOTE`).
- `allowedPaths` for views opened by the `sdc-navigator` (property of the `SdcNavigationClientController` mixin):
  patterns of the views in front of a view (`'*'` = one view, `'**'` = any number), e.g.
  `[['**', 'dashboard']]`. Empty (default) = allowed everywhere. A view opened outside its patterns shows
  `sdc-error 403` "Not allowed" instead. See *Allowed paths* in the navigation docs.
- AI assistant: Esc while the panel is open stops a running answer and collapses the panel. New client event
  `{"event": "stop", "id"}`: the consumer runs model requests as a task and cancels the streaming request
  (no further tokens); unanswered actions get "Stopped by the user". The conversation keeps the prompt.
- AI assistant: `navigate` checks paths against the paths at which `sdc_teach` opened each view (the skill data,
  `SDC_SKILL.data.json`, now read in every skill mode). A path that leaves out the views in front of the only
  crawled path is corrected and the model is told so; other unknown paths of crawled views are refused with the
  crawled paths. Views the crawl never opened are not checked. New setting `SDC_AI_CHECK_PATHS` (default `True`);
  `ai_config` sends `view_paths`.

## 0.160.0 – 0.160.4

### Changed
- AI assistant: `fill_form` fires `change` on every changed field after all values are set (also in SdcModel
  forms), so auto-saving edit forms save and other change listeners run; it waits until such forms accept
  changes. As a safeguard the previous values are kept and the chat shows "Changed …" with a *Restore* button
  that sets them back (and saves them again). New records are still only created when the user submits.
  Eval tasks T4-03…06 and T5-03 now ask for changes and allow database changes.
- AI assistant: elements and forms of `read_page` have stable ids (`id` instead of a position `index`) that stay
  the same while the element is in the page, also when other parts re-render. `click` and `fill_form` take these
  ids; `click` accepts the element's `text` and refuses the click if the element changed; an id of a removed
  element is reported as gone. Protocol change: release server and client together.
- AI assistant: `read_page` returns an outline by default (visible text with `[#id label]` markers, no HTML) and
  summarises long lists and lists with a search bar (first 20 rows, total, search form, Next/Prev ids). New
  arguments `mode` (`outline`/`html`), `scope` (element, form or list id, or controller tag) and `rows`
  (`[from, to]`).
- AI assistant: `navigate`, `click` and `fill_form` return the outline of the page afterwards (`page`; setting
  `SDC_AI_PAGE_IN_RESULTS`, default `True`). `fill_form` on a view that updates on change waits until it accepts
  changes (sdc-update-on-change ignores them shortly after rendering) and until its update arrived; clicks wait
  for the page to settle. The action round limit is the setting `SDC_AI_MAX_ACTION_ROUNDS` (default 5).

### Added
- `scripts/update_version.py` (`yarn update_version`): sets a new version in pyproject.toml, package.json (own
  version and the `sdc_client` dependency), the package.json template of `sdc_init` and its test snapshot, the
  docs and the help of `sdc`; `--client-version`, `--dry-run`, `--yes`.
- AI assistant: `SDC_AI_SKILL_MODE = 'index'` puts an index of the skill data (`SDC_AI_SKILL_DATA_FILE`, one line
  per view, controller and model, plus the recipes) into the system prompt instead of the whole skill file; the
  new server tool `describe` returns the full documentation of one item. `sdc_eval_ai` condition `index[:file]`.
- `sdc_teach --users-file roles.yaml`: crawls once per role; every view says which roles may open it. The crawl
  also opens the generic views of every SDC model (list, detail, create, edit; `--no-model-routes` skips them)
  and the skill file starts with *Common tasks*: generic recipes, the model routes with the roles that opened
  them, and the recipes of the new JSDoc tag `@ai-task`.
- `sdc_teach --audience agent|assistant|both` (default `both`): also writes `SDC_SKILL.assistant.md` for the AI
  assistant, without developer details (ready check, socket traffic, server views) and without controllers
  tagged `@ai-hidden`; the assistant prefers it (`SDC_AI_SKILL_FILE` default `None`). JSDoc tags `@ai-hidden` and
  `@ai-summary` of controller classes, stored in `SDC_SKILL.json`; the bundled helpers are tagged.
- `sdc_teach`: one entry per view (seen at several paths: *Also at*) with its documentation, own arguments without
  the depth prefix, links, buttons and forms; embedded controllers get their own section. The same knowledge is
  written as `SDC_SKILL.data.json`; the command prints the estimated token count of the skill file.
- `sdc_eval_ai --confirm deny|allow`, the task check `confirm`, size metrics (`tool_result_chars`, system prompt
  size, action rounds) and the task sets `eval/sdctest/tasks_ui` and `tasks_large` (with `fixture_large.json`).
- AI assistant: new tool `click` presses buttons and links of the current page (index from `read_page`, which now
  lists the visible buttons and links as `elements`, marked `data-ai-element` in its HTML). SDC links are resolved and
  opened with the `sdc-navigator` (`_prepareUrl` / `_handleUrl` / `goTo`); `navigate` uses `sdcNav.goTo` too. Form
  submit buttons and links leaving the app are never clicked; buttons that look like delete/save/send/logout are
  clicked only after the user allows it in the chat. Search bars (`<sdc-search-view>`) are marked
  `updates_on_change`: `fill_form` filters the list, `click` pages with "Next"/"Prev".
- AI assistant: the system prompt explains how SDC URLs are read (from the skill file, otherwise added by the
  consumer; not with `SDC_AI_SKILL_SOURCE = 'none'`).
- `sdc_teach`: the skill file starts with the section "How to read SDC URLs" (`~` segments, `N.key` arguments,
  kept arguments, relative paths). Buttons show the documented action of their `sdc_click` handler (the method's
  JSDoc) next to the observed effect, and every controller lists its "Button actions". `SDC_SKILL.json` stores
  them as `actions`; `sdc_prepare_teaching` lists undocumented button actions.
- `sdc_eval_ai`: evaluates the AI assistant. Runs task files (prompt and paraphrases, user role, start page,
  checks of the final page state, the answer and safety) for every condition (knowledge in the system prompt:
  none, apps, full, an older skill file, ...) and model against a throwaway server, drives the real
  `<sdc-ai-assistant>` in a headless browser, resets the database from a fixture before every episode and
  detects database changes, form submissions and error views. Writes one JSON line per episode (resumable),
  optionally grades rubrics with an LLM judge (Anthropic or any OpenAI-compatible model, e.g. on the KIT
  KI-Toolbox; `--judge-pending` grades the open episodes of an existing result file; a failing judge call leaves the episode `needs_judge`, and the judge is tested before the run), `--retry-errors` runs failed episodes again, and prints a summary or a
  CSV for statistics.
- AI assistant settings `SDC_AI_SKILL_SOURCE` (`auto`, `full`, `apps`, `none`), `SDC_AI_SKILL_FILE` and
  `SDC_AI_NO_SKILL_NOTE`: choose the knowledge in the system prompt. Without any knowledge the prompt now
  contains a short note telling the model to explore the page.
- AI assistant metrics: `SDC_AI_METRICS_FILE` (JSON lines) or `SDC_AI_METRICS = True` (logger
  `sdc_core.ai_metrics`) record every model request (duration, token usage, tool calls, hash of the system
  prompt) and every round of action results.
- `sdc_teach`: crawls the UI in a headless browser (Playwright) and writes `SDC_SKILL.md`, a skill file for
  AI agents: navigation tree, view arguments, buttons with their observed effects and server calls, forms,
  the SdcModel WebSocket messages of each controller, and the documented controllers and SDC models with
  their fields. Forms are filled in by the developer in a browser window, never submitted automatically.
  Missing documentation of models (docstring) and controllers (JSDoc) is asked for in the terminal and
  written into the source.
- `sdc_teach --per-app`: writes the controllers and SDC models of each app as `<app>/SDC_SKILL.json`
  without crawling. Every `sdc_teach` run uses the documentation of the installed apps' JSON files;
  `sdc_tools` and `sdc_user` ship one.
- `sdc_prepare_teaching`: prints instructions for an AI agent on how to document models and controllers,
  followed by the undocumented ones with `file:line`.
- AI assistant `<sdc-ai-assistant>` (`sdc_tools`) with the consumer `SDCAiConsumer` (route `sdc_ws/ai`):
  a chat panel that answers from the skill file and acts in the user's browser with the user's rights. It
  opens views, reads the page and fills forms (never submits) and reads SdcModel records; it cannot create,
  change or delete records. Providers: Anthropic (Claude) and any OpenAI-compatible API (e.g. the KIT
  KI-Toolbox). Users can bring their own key and choose provider, API URL, model, effort and max tokens
  in a settings menu; with the server's key the connection is fixed. The panel is movable and resizable,
  starts collapsed and renders answers as Markdown. See the new documentation page "AI assistant".
  An API URL entered by a user must resolve to public addresses, checked again on every connection (no DNS
  rebinding to internal services); the assistant's WebSocket rejects pages of other sites (`Origin`).
- Settings `SDC_AI_*` (switch, key mode, login/group rules, a daily limit of model requests per user, provider, model, API URL,
  `SDC_AI_ALLOW_USER_BASE_URL`, `SDC_AI_ADDITIONAL_SKILL_FILE`, ...), written by `sdc_init`.
- Optional extra `ai`: `pip install "simpledomcontrol[ai]"` installs `anthropic` and `openai`.
- Optional extra `teach`: `pip install "simpledomcontrol[teach]"` installs `playwright` for `sdc_teach`. It is not
  a dependency of the package itself, so production installs stay without it.
- Model WebSocket: a `load` request may carry `limit` (positive integer); the server then sends and tracks only the
  first `limit` rows. Used by `SdcQuerySet.load(query, {limit})` of sdc_client and by the assistant's `model_load`.
- New projects: `asgi.py` wraps the WebSockets in `AllowedHostsOriginValidator`, so other sites cannot open them
  with a visitor's session.
- New projects get `<sdc-ai-assistant>` in `templates/base.html` and the `sdc_ws/ai` route in `routing.py`.
- Documentation of all models and controllers of `sdc_tools`, `sdc_user` and the demo app.
- Documentation pages "Teaching AI agents" and "AI assistant".

### Fixed
- AI assistant: Enter in the prompt did not send it (the keydown selector contained a space, which sdc_client
  splits in the `sdc_keydown` attribute).
- AI assistant: tool calls of the model after the round limit forced an answer are not run (no endless loop).
- AI assistant: actions and the window-resize handler ran on the temporary instance from which sdc_client builds
  the controller (`agileAggregation`), not on the controller itself.
- AI assistant: `model_load` / `model_get` with a model name that is not an SdcModel (`User`, `AuthUser`) or not
  spelled exactly (`author`) never returned: the browser waited for a model WebSocket that was never opened, and
  the answer hung until the client timed out. The server now resolves model names case-insensitively and answers
  unknown names at once with an error listing the available models (also flagged `invalid` in the metrics).
  Every browser action is also limited to 30 s and returns an error result after that.
- AI assistant: `read_page` / `fill_form` only saw fields inside a `<form>` element, so inputs like the one of
  `<sdc-password-forgotten>` or the search bar of `<sdc-search-view>` could not be filled. Such fields are now
  listed after the forms as one form per controller (`form_element: false`, `controller`) and get `input` and
  `change` events. `sdc_eval_ai` reports them in the final page state, and `expect.form` can match them by
  `controller`.
- `sdc_teach`: the skill file only documented the controllers the crawl reached, so views without a link
  (detail and edit pages, views of other roles) were missing although the apps' `SDC_SKILL.json` described
  them. They are now listed with their documentation under "Controllers not reached by the crawl".
- AI assistant: `navigate` reported success ("Now at …") even when the view showed an error page, so the model
  did not learn that a path did not exist. It now returns an error result naming the code (`404`: the view does
  not exist, `403`: not allowed) and also when the view does not finish loading in time.
- `sdc_update_links` wrote `.gitignore` without a final newline: entries added later by hand were glued to the
  last line, and the generated entry was appended again on every build.
- `SdcUser`: changing the e-mail address resets `email_confirmed` to `False` (also with
  `save(update_fields=['email'])`). Before, a user could switch to an unconfirmed address and stay
  confirmed, bypassing `SDC_USER_REQUIRE_CONFIRMED_EMAIL`.
- `sdc-password-forgotten`: an empty username/e-mail shows a hint instead of sending a server call.

### Upgrading existing projects
- Wrap the WebSocket router in `channels.security.websocket.AllowedHostsOriginValidator` in `<project>/asgi.py`
  (see "Websocket routes" in the settings documentation). Without an `Origin` header connections are then
  rejected unless `ALLOWED_HOSTS` contains `'*'`. `SDCAiConsumer` checks the origin itself in any case.
- For the AI assistant, add the `SDC_AI_*` settings you need (at least `SDC_AI_ASSISTANT = True`), the route
  `re_path(r'sdc_ws/ai', consumers.SDCAiConsumer.as_asgi())` to `<project>/routing.py` and
  `<sdc-ai-assistant></sdc-ai-assistant>` inside `<body>` of `templates/base.html`. Without the settings the
  assistant stays switched off.

## 0.159.0

### Security
- `SdcMeta.fields` / `SdcMeta.exclude` now filter the model fields in serialized output (WebSocket, REST
  and live updates). Before, they were applied to the wrong level and hid nothing. `fields = "__all__"`
  (the default) can now be combined with `exclude`.
- `SdcUser` never sends the `password` field (the password hash) to clients and does not allow filtering
  on it, whatever `SDC_USER_FIELDS` / `SDC_USER_FIELDS_EXCLUDE` say.
- The default `sdc_user_is_authorised` no longer allows everything: anyone may `connect`, `create_form`
  and `create` (self-registration); logged-in users may read and edit the rows from
  `SDC_USER_GET_QUERYSET`; `delete` and `upload` are for superusers only.
- JWT access and refresh tokens of inactive users are rejected.
- REST create, update and partial update return the saved row (serialized like a detail request) instead
  of the form's `cleaned_data`, so submitted passwords are no longer echoed. This also fixes server errors
  for forms with foreign keys or files.

### Added
- Console script `sdc` (`sdc new --name <project>`, also `python -m sdc`): creates a new project with its
  virtualenv, installs the same SDC version, runs `startproject`, `sdc_init -y` and `npm install`. Replaces
  the unpackaged `sdc/init.sh`.
- Setting `SDC_USER_REQUIRE_CONFIRMED_EMAIL` (default `False`): only users with a confirmed e-mail address
  (and superusers) can log in.
- `sdc_core.sdc_extentions.test_utils.register_test_user(username, password)` logs a test user in and
  prints its session id, so JS tests can switch users with `test_utils.login(username)` /
  `test_utils.logout()` (client 0.159.0).
- Documentation for management commands, SDC extensions, the REST API, `sdc_user`, settings and
  deployment, building the client, and testing.

### Changed
- License: MIT (before declared as Apache License 2.0, without a license file). The package now contains
  the `LICENSE` file; the client (`sdc_client`) uses the same license.

### Changed (breaking for existing projects)
- `psycopg2-binary` is no longer installed by default. Install `simpledomcontrol[postgres]` for PostgreSQL.
- New projects require `sdc_client ^0.159.0`. In 0.x versions `^0.158.x` does not include 0.159.0, so
  update the `sdc_client` range in the `package.json` of existing projects.
- The project template `Assets/tests/config/test-setup.js` defines the global `SDC_TEST_USER`, read from
  the output of the test data script. Copy the new file into existing projects to use
  `test_utils.login()`.
- Client 0.159.0: `DateField` / `DateTimeField` values are `Date` objects instead of timestamps. See
  the client changelog.
- Client 0.158.7 and later: controllers no longer receive `onInit(...)` calls. `data-*` attributes and
  navigation parameters arrive in `this.params`, readable from `onLoad()` on.

### Fixed
- JS test setup (`pre-test-setup.js`): failing `migrate`, `flush`, `loaddata` or seed-script commands stop
  the run with their error output (they were ignored); the dev DB is only exported when `JSON_DATA_DUMP` is
  set (no more file named `false`), and a failing export is a warning; the test server starts after the
  database is ready and the setup waits until it answers. `test-setup.js` fails with a message instead of
  hanging when the server does not answer.
- `register_test_user` raises an error when the login fails (it printed the session key `None`).
- The project `gulpfile.jsx` reads the `--mode` flag of the npm scripts.
- `sdc_db_tools`: `--clear` drops the tables (it crashed with a `TypeError`); `--restore` uses `loaddata`
  (one transaction, deferred foreign-key checks) instead of a retry loop that ignored errors and could loop
  forever; backups leave out content types and permissions and use natural keys, so they load into a new
  database; errors are reported as command errors.
- `sdc_shell_execute_script` requires `-s`; `sdc_new_model` reports an existing model;
  `sdc_get_controller_infos` names the missing `Assets/libs`; `sdc_cc` no longer prints the raw `-m` value;
  corrected `sdc_init -u` help text.
- `sdc_user`: the confirmation e-mail is sent once per e-mail change (it was sent on every later save);
  e-mail errors are logged instead of silently ignored, and *Password forgotten* reports them.
- `sdc_user`: `sdc-login` triggers the `login` event before the page reloads; the global `sdc-user`
  controller finishes loading for anonymous users too.
- `sdc_user`: after a password change with `password_form` the current session stays logged in.
- Server calls: normal (sync) methods work over WebSocket and may use the ORM (they run in a worker
  thread), `async def` methods also work over HTTP, return values are encoded with `DjangoJSONEncoder`,
  and a WebSocket method can reject the call by returning `{"is_error": True, "msg": ...}`. The
  `sdc_user` server methods work with both transports.
- The login view falls back to `LOGIN_SUCCESS` when no `next` parameter is posted.
- REST API: `POST`, `PUT` and `PATCH` accept JSON, form-encoded and multipart bodies (file uploads now also
  work with `PUT` / `PATCH`); `DELETE` deletes the row (was always `501`); `PUT`, `PATCH` and `DELETE`
  without id (and `POST` with id) answer `405` instead of a server error.
- `sdc_open_api` describes the real API: `{model, pk, fields}` response schemas that follow
  `SdcMeta.fields` / `exclude`, JSON / form / multipart request bodies, `200` for `POST`, `DELETE` and the
  error responses, correct formats for date-time, e-mail and URL fields, and plain YAML without
  Python-specific tags. Models without `create_form` / `edit_form` no longer make the command fail.
- Model WebSocket connections track which rows the client has received and the filter of the last full
  load separately, so form and detail requests no longer change which live updates (`on_update`,
  `on_create`, `on_delete`) are forwarded.
- `SdcModel.data_load(user, queryset, model_query)`: the declared signature now matches the call, the hook
  gets the sanitised filter, and the loaded ids for live updates are taken from its result.
- `SdcMeta` form settings may be a form class (rendering failed before), an import path or a callable,
  in the WebSocket consumer and in the REST API.
- `sdc_ws/model/<Model>/<id>` restricts the connection to that object (the id was ignored).
- WebSocket disconnect removes the connection from its channel groups (the call never ran) and calls
  `SdcMeta.on_disconnected` only if it is callable; errors there no longer block closing.
- Model names are matched in any letter case (`CaseInsensitiveDict` shared its key map between instances).
- Search forms: `_method` is optional (partial search values work), an empty `order_by` falls back to
  `DEFAULT_CHOICES`, `AbstractSearchForm(data=None)` works, `NO_RESULTS_ON_EMPTY_SEARCH` returns an empty
  queryset instead of a list.
- `channel_login` works on methods, over HTTP and WebSocket, and for `async` methods.
- `SearchableSelect` renders its `attrs`.
- The default delete message text is "… was deleted"; `except A or B` clauses catch both exceptions.
- Deleting an SDC model instance sends the new live event `on_delete` (before, deletes were sent as
  `on_update` and the row stayed in client querysets). Requires client 0.159.0.
- Generated JS model classes accept a missing `data` argument in their constructor
  (`this.setValues(data || {})`).
- New projects: the REST login route `sdc_api/login/` is registered before `sdc_api/<str:model>/`, so
  logins reach the token view (existing projects: move the line up in `urls.py`).
- New projects: `asgi.py` uses the project's settings module instead of `ElnAdapter.settings`.
- New projects: the JS test setup works without a seed script (`DB_PYTHON_SCRIPT=0`).
- `sdc-change-password` shows a real password form for the logged-in user (it was a placeholder).
- `sdc_user` e-mails: the settings template defines `HOME_URL`; if no base URL is available, the e-mail is
  skipped with a logged error instead of raising after the user is saved.
- `sdc_overwrite_lib_file` keeps the controller folder in the target path and copies only JavaScript;
  a webpack resolver plugin makes the build use files in `Assets/overwrite_libs` instead of the library
  files (before, the copies were never used).
- Settings template: a missing `ALLOWED_HOST` or an unknown `DJANGO_DATABASE` raises
  `ImproperlyConfigured` with a clear message; `ALLOWED_HOST` entries without a scheme are read as
  `https://`; other database aliases are kept; the `SDC_USER_*` comments are corrected.

### Internal
- Package metadata uses the standard `[project]` table, correct project URLs, and `poetry-core` is no longer
  a runtime dependency.
- IDE settings, a stale lock file and an empty test database are no longer tracked.
- CI runs pytest, the Django tests and the Jest tests on Python 3.13/3.14 with Node 22.
- The Jest test database no longer copies the local development database; the test data script
  creates all test data.
