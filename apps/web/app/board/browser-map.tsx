"use client"

import dynamic from "next/dynamic"

// Drawn only in the browser, because the saved boards are there.
const BrowserMap = dynamic(
  () => import("./board-editor").then((module) => module.BoardEditor),
  { ssr: false }
)

export { BrowserMap }
