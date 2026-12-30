import { spawn } from "node:child_process"
import { randomBytes } from "node:crypto"
import { mkdirSync, readFileSync } from "node:fs"
import { createServer } from "node:net"
import path from "node:path"
import { setTimeout as wait } from "node:timers/promises"
import { parseEnv } from "node:util"

import { app, BrowserWindow, dialog, shell } from "electron"

// Holds the packed API and web app. `pnpm start` uses the last packed ones.
const RESOURCES = app.isPackaged
  ? process.resourcesPath
  : path.join(import.meta.dirname, "build")
const START_TIMEOUT_MS = 60_000
// Never change this. The window keeps the user's map under its address, so with
// another port the map would be gone.
const PORT = 43117

async function checkPort() {
  const server = createServer()
  await new Promise((resolve, reject) => {
    server.once("error", () =>
      reject(
        new Error(
          `Port ${PORT} is in use. Quit the program that uses it, which may be another copy of Character Map, then try again.`
        )
      )
    )
    server.listen(PORT, "127.0.0.1", resolve)
  })
  await new Promise((resolve) => server.close(resolve))
}

// Starts the API, which also serves the web app. It keeps its files in
// ~/Library/Application Support/Character Map. It stops when its input closes,
// which happens even if this app crashes.
function startApi() {
  const folder = app.getPath("userData")
  mkdirSync(folder, { recursive: true })
  const settings = readFileSync(
    path.join(import.meta.dirname, "api.env"),
    "utf8"
  )
  return spawn(path.join(RESOURCES, "api", "api"), [String(PORT)], {
    cwd: folder,
    stdio: ["pipe", "inherit", "inherit"],
    // Not this app's own variables: an API key among them would replace the login.
    env: {
      HOME: app.getPath("home"),
      TMPDIR: app.getPath("temp"),
      ...parseEnv(settings),
      COOKIE_SECRET: randomBytes(32).toString("hex"),
      PROMPTS_DIR: path.join(RESOURCES, "api", "_internal", "prompts"),
      WEB_DIR: path.join(RESOURCES, "web"),
    },
  })
}

async function waitUntilReady(url, api) {
  const end = Date.now() + START_TIMEOUT_MS
  while (Date.now() < end && api.exitCode === null) {
    const response = await fetch(url).catch(() => null)
    if (response?.ok) return
    await wait(100)
  }
  throw new Error("Its server did not start.")
}

function openWindow(url) {
  const window = new BrowserWindow({ width: 1440, height: 900 })
  // Links, such as the ChatGPT sign-in, open in the user's own browser.
  window.webContents.setWindowOpenHandler(({ url: link }) => {
    if (link.startsWith("https://") || link.startsWith(url))
      shell.openExternal(link)
    return { action: "deny" }
  })
  window.webContents.on("will-navigate", (event) => {
    if (!event.url.startsWith(url)) event.preventDefault()
  })
  window.loadURL(url)
}

async function start() {
  try {
    await checkPort()
    const url = `http://127.0.0.1:${PORT}/`
    await waitUntilReady(url, startApi())
    openWindow(url)
  } catch (error) {
    dialog.showErrorBox("Character Map could not start", error.message)
    app.exit(1)
  }
}

// Not a top-level await: Electron is only ready once this file has loaded.
app.whenReady().then(start)
