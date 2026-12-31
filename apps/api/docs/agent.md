# The character-graph agent

Ask about a movie or series. The agent maps its characters and their
relations as a graph, and edits that graph when you ask. The CLI prints the
reply, then the graph:

```sh
uv run python -m src.main "Who are the main characters in Breaking Bad?"
```

Set `GEMINI_API_KEY` in `.env` first. Get one at aistudio.google.com/apikey.

## Serve the chat panel

The web app's chat panel talks to `src/server.py`:

```sh
uv run uvicorn src.server:build_app --factory --reload --port 8000
```

`POST /agent` takes an AG-UI `RunAgentInput` and streams the run as SSE
events while it happens:

```sh
curl -N localhost:8000/agent -H 'Content-Type: application/json' \
  -d '{"threadId":"t1","runId":"r1","messages":[{"id":"m1","role":"user","content":"Who are the main characters in Dark?"}]}'
```

- `threadId` is the session id. A new one starts a chat; sending it again
  continues that chat, so the model sees the earlier turns. Sessions live in
  memory and end when the server stops.
- Only the last user message is read, because the session keeps the history.
- The run streams `RUN_STARTED`, then `STEP_STARTED` and `STEP_FINISHED`
  around each model call.
- Within a step, the model's thought summaries stream as `REASONING_*` and its
  text as `TEXT_MESSAGE_*`. Text the model writes before a tool call is a
  message of its own. A guardrail's answer comes as one piece.
- The model answers in JSON, as a list of blocks, but clients never see it.
  The server sends only the text of the `message` blocks, as one message with
  a blank line between blocks.
- The other blocks edit the graph of characters, relations and groups. Each one goes
  out as a `STATE_DELTA` as soon as it is complete. The run starts from the
  graph in `state`, `{ characters, relations, groups }`, all keyed by id. Two characters
  have at most one relation each way. A block that can't be applied, such as a
  second one, is skipped, and the run records why.
- A `remove_character` or `remove_group` block waits for the user. The run then
  ends with an `interrupt` outcome that lists the `removals`, each
  `{ kind, name }`. The next run's `resume` answers
  it with `{ interruptId, status, payload }`:
  - `resolved` with `payload: true` removes them, and with `false`
    keeps them. Such a run makes no model call.
  - `cancelled` keeps them too, and the run answers the new user message.
- Before the user's message, the model reads a `[Board update]` note with what
  the graph can't show: each entry of `context`, such as the selected cards,
  the edits since the last message, and the blocks of its last answer that were
  skipped. With nothing to tell, there is no note.
- The panel sends those edits in `forwardedProps`, as `{ edits }`, oldest first.
  Each is `{ by, changes }`, where `by` is `user` or `agent` and a change is
  `{ id, before, after }`. An added item has no `before`, and a removed one no
  `after`.
- After the reply, one more `STATE_DELTA` sets the photos of the characters the
  agent added, and of those it named in an `add_photos` block. It never replaces
  a photo. A chat that has read no plot gets none. The run records which of the
  named ones got no photo.
- `CUSTOM` `work_step` shows work of the server's own in the panel's work log,
  such as that search for photos. It is `{ id, kind, status, doing, done }`, and
  one with the same `id` replaces the last. To show other work, call
  `UiStream.send_step` before and after it, with `failed=True` if it failed.
  The panel needs no change, unless the `kind` should have its own icon
  (`step-icon.tsx`).
- After each model call, `CUSTOM` `context_usage` carries `{ used, window }`:
  that call's input and output tokens, without thinking, and the model's token
  budget. It drops on the first call after `ContextBudget` summarizes older
  runs.
- A chat's first run also sends `CUSTOM` `chat_title`, a short title for the
  chat, as soon as the model has written it. If that fails, the run goes on
  without one, and later runs don't try again.
- Each tool call is `TOOL_CALL_START`, `TOOL_CALL_ARGS` and `TOOL_CALL_END`,
  then `TOOL_CALL_RESULT` once the tool has run.
- The run ends with `RUN_FINISHED`, which carries the run's token `usage`. A
  failed run ends with `RUN_ERROR` instead, and keeps the text sent so far.
- A chat takes one run at a time. A second run on it gets `409` until the
  first ends, even if the client stopped listening.
- Browsers may call it only from the origins in `CORS_ORIGINS`.

## How it works

The code is in three folders:

- `agent/` is the generic harness: the loop, providers and guardrails. It
  knows nothing about blocks or AG-UI.
- `gen_ui/` is what the chat panel needs. `blocks.py` has the JSON Schema of
  the answer and reads the text out of it, even before the JSON is complete.
  `graph.py` has the graph and applies the blocks to it. `stream.py` turns a
  run's events into AG-UI events.
- `src/` is the app: the movie tools, settings, server and CLI.

`src/main.py` `build_agent()` puts them together:

1. **Prompt.** `prompts/character_graph.md` tells the model to call
   `find_plot`, list every character the plot or cast list names, and edit
   the graph in blocks. Each relation must read as a sentence the tool
   text states, such as "Saito hires Cobb". The prompt ends with the graph as
   it is now, rebuilt before each model call.
2. **Tools.** `find_plot`, in `docs/movie_tools.md`.
3. **Models.** `LLMService` tries `LLM_CHAIN` in order. A model that is rate
   limited rests for `llm_unavailable_rest_seconds`, and the next one answers.
   Once a reply has started to stream, a failure ends the run with
   `RUN_ERROR` and the code `reply_broken`, because another model cannot
   continue it.
4. **Middleware**, cheapest first:
   - `StepBudget` caps the steps of a run.
   - `TieredApproval` blocks or pauses tool calls that match
     `tool_blocked_rules` or `tool_approval_rules`. On a pause, the CLI
     asks `y/N`. `UiStream` checks each `remove_character` and `remove_group`
     block here too, as if it were a tool call. The rule for it is in `config.toml`.
   - `ToolResultSanitizer` caps tool output at `tool_output_max_chars`. It
     also marks the output as data with an evidence id, such as `E1`.
   - `ContextBudget` summarizes older runs when a call's input passes
     `llm_token_budget × context_compress_threshold`.
   - `InputGuard` refuses off-topic or injected messages. It joins only when
     `DECIDER_URL` is set, because it needs a decider service.
   - `DocumentReader` comes after `InputGuard`, so a refused message is never
     read. Before the first model call, a reader sub-agent, with no tools, writes
     notes on each attached document not yet read through. A long document is
     read in parts of about `document_chunk_tokens`, one after another and at
     least `document_chunk_interval_seconds` apart. Each part gets its own
     notes, joined under its lines, so a later part cannot lose an earlier
     one's. The notes and how far they got are saved with the document. Every run then has the notes of the chat's documents in its
     system prompt
     (`RunState.system_notes`). A hook cannot reach the panel, so it shows the
     "Reading…" step through `RunState.send_step`, which the server sets to
     `UiStream.send_step`. A part it cannot read stops the run with a message,
     and the next message goes on from that part.

## Models

`gemini-3.5-flash-lite` is first and `gemini-3.1-flash-lite` is second. Both
are free on the Standard tier, and each model has its own daily quota, so
the second takes over when the first is used up. In Oct 2026 readings, each
allowed about 15 requests a minute and 500 a day. 2.5 Flash-Lite and the
Flash models allowed only 20 a day. Google does not publish these numbers;
check the project's limits at aistudio.google.com/rate-limit.

One question takes about three model calls.

`gemini_thinking_level` in `config.toml` sets how hard the chat's model thinks.
`gemini-3.5-flash-lite` sends thought summaries only from `medium` up, and
`gemini-3.1-flash-lite` sent none at `medium`. Every Gemini model in the chain
must accept a thinking level.

### OpenAI and the ChatGPT login

The `openai` provider calls the Responses API. To use it, set `LLM_CHAIN` to
`[{"provider":"openai","model":"gpt-6.1-terra"}]`. A server that only has Chat
Completions does not work with it.

With `OPENAI_API_KEY`, calls are billed to the key. Without it, they use the
ChatGPT plan of the user who signed in. This is OpenAI's
[ChatGPT plan usage](https://developers.openai.com/siwc/token-sharing-open-source),
a preview for open-source apps that run on the user's computer.

- `GET /auth/login` sends the browser to OpenAI, which sends it back to
  `/auth/callback`. With `?other_account=true`, any account can sign in.
- `GET /auth/status` says whether a login is `required`, and who is signed in. It
  is required when `LLM_CHAIN` has an `openai` model and none of its models has an
  API key. The chat panel then shows "Continue with ChatGPT" until the user signs in.
  `uses_plan` is true once signed in, unless a model with an API key comes first in
  the chain. The message box then shows "Using ChatGPT plan".
- `DELETE /auth/login` signs out.

These routes answer only to the computer the API runs on, because one login pays
for every chat. It is kept in `chatgpt_login_file`, which only its owner can read,
and is renewed as needed. Signing out keeps the ids of the app and the account, as
OpenAI asks, so the same account can sign in again with no new setup. "Use another
account" registers the app again for the new account, and forgets the old one once
that sign-in works.

## Not used by this agent

These parts load and type-check, but `build_agent()` does not add them:

- **Skills, skill scripts and the Docker sandbox.** No skills exist in
  `skills_dir`, and there is no sandbox image.
- **Sub-agents and `ReviewGate`.** These need a reviewer agent.
- **`GroundingGate`.** It needs `answer_as_claims=True` and the
  `grounding_*` prompts.

## Traces

Tracing is on when Phoenix answers at `PHOENIX_COLLECTOR_ENDPOINT`:

```sh
docker compose up -d phoenix
```

Open Phoenix at http://localhost:6006. It keeps its data in the
`music-agent_phoenix-data` volume, so stop the music-agent Phoenix first:
both use port 6006 and the same database.

Each run shows `run_loop`, its `llm.chat` calls and the tool spans.
