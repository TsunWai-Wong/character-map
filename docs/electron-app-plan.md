# Character map as a Mac app, with ChatGPT login

**Result:** a DMG that runs the board and our agent on the Mac. "Continue with ChatGPT" turns the agent on. Without it, the board still works.

## How it fits together
- A small [Tauri](https://tauri.app) app starts our Python API on a fixed `127.0.0.1` port and opens a window on it. The port must never change, because the window keeps the saved map under its address. The API also serves the web app, so both share one address.
- Login uses OpenAI's official [ChatGPT plan usage](https://developers.openai.com/siwc/token-sharing-open-source) flow. It needs no API key and is still a preview.
- ChatGPT is one more provider beside Gemini. The agent loop, tools, prompts and guardrails stay as they are.
- `LLM_CHAIN` picks the provider: Gemini in your `.env`, ChatGPT in the DMG. No Gemini key ships.

## Steps
1. **Test the risky part first.** A throwaway script logs in with your account, then makes one tool call and one block answer. If OpenAI refuses your plan or region, or our tools, we stop and rethink.
2. **Provider:** change `agent/providers/openai_provider.py` from Chat Completions to the streamed Responses API, and add the structured reply that chat titles need. It uses `OPENAI_API_KEY` if set, or else the ChatGPT login. No new provider file. Local servers that only have Chat Completions stop working; nothing uses one today.
3. **Login:** add `agent/providers/chatgpt_login.py`, and `src/login_routes.py` with login, callback, status and sign-out routes. Tokens go in a file only the user can read, and refresh by themselves.
4. **Chat panel:** when signed out, show "Continue with ChatGPT" and turn off sending. When signed in, show "Using ChatGPT plan" in the message box. "Manage usage" and "Sign out" are in Settings on the home page. After signing out, "Continue with ChatGPT" takes the same account, and "Use another account" replaces it. With Gemini, nothing changes.
5. **Web build:** set Next.js to static export with unoptimized images. The API serves that folder when `WEB_DIR` is set.
6. **Mac app:** add `apps/desktop`, a Tauri app with one `main.rs`. It uses macOS's own web view, so the app is 60 MB. The first version used Electron, which brings its own copy of Chrome, and was 305 MB. The app starts and stops the API, opens login in the normal browser, and keeps files in `~/Library/Application Support`. It also lifts the daily call caps and the 60-second document wait, which exist for Gemini's free tier.
7. **DMG:** PyInstaller packs the API and Tauri makes the DMG, with one `pnpm dist` command. Apple silicon only.
8. **Saving:** keep one map (cards, places, edges, groups and title) in the browser's storage, and show it again at the next start. The chat is not kept.
9. **License:** add MIT.

## Checks
- Tests for the provider and login with fake replies, plus lint, typecheck and pytest.
- Install the DMG, then: edit signed out, sign in, map The Matrix, attach a file, sign out, quit, and confirm no API process is left. Open it again and find the same map.

## Decided
- **Saving:** the board is not saved today, so quitting the app loses the map. Add one auto-saved map (step 8).
- **License:** OpenAI offers this to open-source and locally hosted apps. The repo is public, so it gets the MIT license (step 9).
- **Sharing:** without a paid Apple Developer account, other people must allow the app in System Settings. Start unsigned.
- **New packages:** `@tauri-apps/cli` (and Rust, to build the app), `pyinstaller` and `pyjwt` (checks the login token) are OK to add.

**Left out:** auto-update, Windows, Intel Macs, a model picker, keeping several ChatGPT accounts at once.
