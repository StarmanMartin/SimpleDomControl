# Server calls: progress, timeout, cancel

## Goal

Long-running server calls (`this.serverCall(name, args)` → view method `name(self, channel, **kwargs)`) can report
progress to the caller and can time out. The same server method works over both transports (WebSocket and the
HTTP fallback), and agents (kit and MCP) know how to write such a method.

## Current state (0.172.0)

Client `sdc_server_call.js`, server `SDCConsumer.receive` (`sdc_core/consumers.py`) and
`SDCView.dispatch` (`sdc_core/sdc_extentions/views.py`):

- **No timeout.** The WebSocket path keeps `[resolve, reject]` in `OPEN_REQUESTS[id]` until a reply with that id
  arrives or the socket closes (then every open call is rejected with `{}`). The HTTP path is a `$.post` without a
  `timeout`. A hanging method leaves the promise pending forever.
- **No progress API.** A method can push `await channel.state_sdc_event({'event': …, 'payload': …})` over the
  WebSocket; the client triggers that event for every controller registered with `on(event, controller)`. The
  event carries no call id, so it cannot be tied to the call, and over HTTP `channel` is the request and nothing is
  pushed.
- **Generator methods are broken.** The WebSocket path sends the first `yield` as the result and then iterates
  the rest with `for x in gen: pass` *on the event loop*: blocking work there stalls the consumer, ORM access
  raises `SynchronousOnlyOperation`, and later values are discarded. The HTTP path does not handle generators at
  all (`send_success(_return_data=<generator>)` fails to serialize).
- **Calls on one socket are serialized.** `AsyncWebsocketConsumer` handles one message at a time, so a long call
  blocks every later server call of the same page until it returns.

## Decisions (proposed)

- **D1 Server API.** `send_progress(channel, data)` in `sdc_core.sdc_extentions.response`, usable from sync and
  async methods (`await send_progress(...)` in async code, plain call in sync code). The consumer keeps the id of
  the running call in a `contextvars.ContextVar`, so methods do not pass ids around.
- **D2 Wire format.** New message `{"type": "sdc_progress", "id": <call id>, "data": <json>, "is_error": false}`.
  Old clients ignore unknown types; a new client with an old server just never gets progress.
- **D3 HTTP fallback.** `send_progress` collects the values on the request; the response carries them as
  `_sdc_progress` next to `_return_data`, and the client replays them to `onProgress` before resolving. Same
  semantics on both transports, only not live over HTTP. The MCP probe (HTTP) sees them too.
- **D4 Client API.** `serverCall(name, args, {onProgress, timeout})` — a third, optional argument; existing calls
  are unchanged. `timeout` (ms, default none) rejects with `{timeout: true}` and removes the entry from
  `OPEN_REQUESTS`; over HTTP it becomes `$.ajax({timeout})`. A global default may come from
  `window.SDC_SERVER_CALL_TIMEOUT`.
- **D5 Concurrency.** Each WebSocket call runs as its own `asyncio` task, so a long call no longer blocks later
  calls of the same socket. Tasks are tracked per consumer and cancelled on disconnect.
- **D6 Generators.** Keep the existing meaning (the first `yield` is the result, the rest runs afterwards) but run
  the rest in a worker thread (`sync_to_async`); over HTTP take the first value and run the rest before the
  response is sent. Values after the first are discarded as today; progress goes through `send_progress`.

## Milestones

### M1 — Fix server-call bugs (no protocol change, patch release) — **done**

Status: `SDCConsumer.receive` starts one task per call (`_calls`, cancelled in `websocket_disconnect`); each call
runs in its own `ThreadSensitiveContext`, so sync methods get their own worker thread. That was not in the plan:
without it all thread-sensitive sync calls of the process share one thread, so a slow sync method on one page
delayed server calls on every other page (`test_sync_calls_of_different_sockets_do_not_share_one_thread`).
Generators per D6 in `consumers.finish_generator` and `views._generator_result`, sync and `async def`. Tests:
`pytests/test_server_calls.py` (6 of its 10 tests fail on 0.172.0). Open: `SDCModelConsumer` is a sync consumer
and still runs in that shared thread (channels' `database_sync_to_async`); a slow model action of one user
delays model actions of all users — check under load before changing it.


- WP1.1 Generator methods per D6, over both transports.
- WP1.2 Calls as tasks per D5; cancel on disconnect.
- WP1.3 Tests in `pytests/` (consumer via `channels.testing.WebsocketCommunicator`, HTTP via the test client):
  generator with ORM access, two concurrent calls on one socket, disconnect during a call.

**Exit:** tests pass; no change to the client.

### M2 — Progress and timeout (protocol change, server and client in lockstep) — **done**

Status: `send_progress` in `sdc_core/sdc_extentions/response.py` with the context var `current_call` (set per call
task in `SDCConsumer._run_call`); `_sdc_progress` in `SDCView.dispatch`. Client: `callServer(..., options)` /
`AbstractSDC.serverCall(name, args, options)`; open requests are objects `{resolve, reject, onProgress, timer}`.
Tests: `pytests/test_server_calls.py` (16), client `test/sdc_server_call.ai.test.js` (+7). Differs from the plan:
in an `async def` method `send_progress` must be awaited (one function, returns an awaitable when called on the
event loop); an HTTP timeout also rejects with `{timeout: true}` and shows no error message. Not tested end to end
with the real client in a browser (`yarn sdc_test` needs the released sdc_client).


- WP2.1 Server: `send_progress` (D1), `sdc_progress` messages (D2), `_sdc_progress` over HTTP (D3).
- WP2.2 Client: `serverCall(name, args, {onProgress, timeout})` (D4) in `AbstractSDC.serverCall` and
  `sdc_server_call.js`; rebuild `dist/`.
- WP2.3 Tests: pytests for both transports; Jest tests in the client for progress order, timeout cleanup of
  `OPEN_REQUESTS`, and a late reply after a timeout (ignored).
- WP2.4 Docs: `DOCUMENTATION.md` (server-call channel), CHANGELOG.

**Exit:** a method that calls `send_progress` three times gives three `onProgress` calls before the promise
resolves, over the WebSocket and over HTTP; a timed-out call rejects and leaves no entry behind.

### M3 — Agent kit and MCP — **done**

Status: the kit's `sdc-controller` skill describes `send_progress`, the `serverCall` options and generator
methods in four lines (replaces the interim note). SimpleDomControlMCP: the probe returns `_sdc_progress` as
`progress` in the `call_server_method` result (`target_behaviour._server_call`, test
`tests/test_target_behaviour.py`), docstring and README. WP3.3 dropped: M1 made generator methods safe, so
`sdc_agent check` needs no warning.


- WP3.1 Kit skill `sdc-controller`: replace the interim "long calls" note (current behaviour, 0.172.x) with
  `send_progress` and the `serverCall` options; keep it to a few lines (start-context budget, agents.plan.md).
- WP3.2 MCP (SimpleDomControlMCP): `call_server_method` returns the collected progress values as `progress`
  next to the result (from `_sdc_progress`, D3), so agents can check a progress-reporting method without a browser.
  The guidance text comes from the project's kit, so no MCP knowledge change is needed beyond the tool result and
  its docstring.
- WP3.3 `sdc_agent check`: warn about generator server methods that access the ORM in the generator body? Only if
  M1 does not make that safe — decide after M1.

**Exit:** `pytests/test_agent_kit.py` and the MCP tests pass; the kit text matches the released API.

### M4 — Cancel (optional)

- Client sends `{"event": "sdc_cancel", "id": …}` on timeout or on an explicit `promise.cancel()`; the consumer
  cancels the task of that call (async methods only; sync methods in a worker thread cannot be stopped and finish
  in the background).

## Dependencies

- M2 needs M1's per-call tasks for the call id context (D1) to be reliable with concurrent calls.
- mcp.plan.md M6 "Server calls of `SDCView`s as MCP tools": if built, it should report progress the same way as
  WP3.2.

## Risks

- `send_progress` from a sync method runs in a worker thread and must use `async_to_sync(channel.send)`; the
  context var must be copied into that thread (`sync_to_async` does copy contextvars).
- Running calls as tasks changes ordering: two calls of one page may now finish out of order. Code that relied on
  the serialization (rare) needs to chain its promises.
