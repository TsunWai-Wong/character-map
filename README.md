<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/logo-dark.gif" />
    <img src="docs/logo.gif" alt="Link" width="100%" />
  </picture>
</p>

# Link: Character Relationship Map

A shared canvas where you and an AI agent turn a story into a map of its characters.

![A character map of the novel Dune, with the chat panel beside it](docs/screenshot.png)

## Features

- **Map a movie or series:** name it, and the agent draws who is who and how they are connected.
- **Map your own text:** attach a `.txt`, `.md`, `.epub` or `.pdf` file, such as a novel.
- **Edit together:** you and the agent can both change characters, relations and groups.
- **Your edits come first:** the agent never overwrites a field you changed during its run.
- **Ask before deleting:** the agent waits for your approval before it removes a character or group.
- **Automatic layout and photos:** the board arranges itself and looks up character photos.
- **Saved as you go:** the browser or the Mac app keeps your maps, and the home page lists them all.

## Download

**[Download the Mac app](https://github.com/TsunWai-Wong/character-map/releases/latest)**

You need a Mac with Apple silicon, macOS 14 or later, and a ChatGPT plan for the agent. Without signing in, you can still draw maps yourself.

macOS blocks the app the first time, because it is not signed with an Apple Developer account. To allow it, go to System Settings > Privacy & Security and click **Open Anyway**.

## Quick start

You need Node.js 20+, [pnpm](https://pnpm.io), [uv](https://docs.astral.sh/uv/) and a [Gemini API key](https://aistudio.google.com/apikey).

1. Install the packages and copy the settings files.

   ```bash
   pnpm install
   cp apps/web/.env.example apps/web/.env.local
   cp apps/api/.env.example apps/api/.env
   ```

2. Set these values in `apps/api/.env`.

   ```bash
   GEMINI_API_KEY=<your key>
   COOKIE_SECRET=<any long random text>
   APP_USER_AGENT="character-map/0.1 (contact: <your email>)"
   ```

3. Start the agent.

   ```bash
   cd apps/api
   uv run uvicorn src.server:build_app --factory --reload --port 8000
   ```

4. Start the web app in a second terminal, from the repo root.

   ```bash
   pnpm dev
   ```

5. Open http://localhost:3000 and ask "Map the characters of The Matrix".

## Build the Mac app

The Mac app needs no API key, because the agent uses the ChatGPT plan of the user who signs in. To build it, you also need [Rust](https://rust-lang.org/tools/install).

```bash
pnpm install
pnpm dist
```

This makes a DMG in `apps/desktop/src-tauri/target/release/bundle/dmg`.

## How it works

```mermaid
flowchart LR
    U[You] -- edit --> B[Board]
    B -- graph and your edits --> A[Agent]
    A -- finds the plot --> W[Wikipedia, Fandom]
    A -- small edit blocks --> B
```

- **Shared state:** the board and the agent work on the same graph. It is sent over [AG-UI](https://docs.ag-ui.com), a protocol between agents and user interfaces.
- **Your turn:** you edit the board. The graph and your edits are sent with your next message.
- **The agent's turn:** it looks up the plot or reads your file. Then it sends small edits back to the board.

More details are in [apps/api/docs/agent.md](apps/api/docs/agent.md) and [apps/api/docs/movie_tools.md](apps/api/docs/movie_tools.md).

## Evaluation

### Where plots come from

The agent needs a full plot to draw a good map. Three free sources were tested with 4 movies and 4 episodes.

| Source | Words for a movie | Words for an episode | Notes |
|---|---|---|---|
| Wikipedia article | 526 to 689 | 330 to 576 | Every movie, and 3 of 4 episodes |
| Fandom | 825 to 1,630 | 1,468 to 3,390 | Very detailed, but only for 2 movies and 3 episodes |
| TVmaze | no movies | 6 to 25 | Only a short teaser |

So the agent tries Wikipedia first, then Fandom. See [docs/plot-api-experiment.md](docs/plot-api-experiment.md).

## Project structure

- `apps/web`: the Next.js app with the board and the chat panel.
- `apps/desktop`: the Mac app, made with [Tauri](https://tauri.app). It starts the API and shows the web app.
- `apps/api/agent`: the agent loop, models and guardrails.
- `apps/api/gen_ui`: the graph, the edit blocks and the AG-UI stream.
- `apps/api/src`: the server, settings and movie tools.
- `packages/ui`: shadcn components and design tokens.
- `packages/shared`: shared types and sample data.

## Technical details

### Small edits, not a new graph

- **Problem:** A model that rewrites the whole graph can lose your work.
- **Solution:** The agent answers in blocks. One block is one small edit, such as `add_character` or `update_relation`. The server reads each block while the model is still writing.
- **Result:** Cards appear one by one. Anything the agent does not name stays the same.

### Two editors at the same time

- **Problem:** You may change a card while the agent is working on it.
- **Solution:** The board compares itself with the agent's copy of the graph. Any difference is your edit. The agent's change to that field is skipped.
- **Result:** Your edit wins.

### Knowing what you did

- **Problem:** A graph shows only how things are now. If you add a card and delete it, nothing is left to see.
- **Solution:** The board records every edit in order. The list is sent with your next message. The agent reads it as a short note, such as "The user removed Mia".
- **Result:** In a browser test, the agent brought back a deleted card when asked.

### Reading a whole novel

- **Problem:** A novel can be too long for one model call.
- **Solution:** A reader sub-agent reads it in parts. It writes notes on each part. The main agent then works from the notes.
- **Result:** If one part fails, your next message continues from there.

### Arranging the board

- **Problem:** A big map gets messy. Lines cross and cards are far apart.
- **Solution:** Related cards are placed close together. Each group stays in one place. The app tries several layouts and keeps the best one.

### Staying inside the free limits

- **Problem:** Free models allow only a set number of calls a day.
- **Solution:** There is a daily cap for each user, each IP address and the whole app. When one model is used up, the next one takes over.

## Checks

```bash
pnpm lint && pnpm typecheck
cd apps/api && uv run pytest
```

## License

[MIT](LICENSE)
