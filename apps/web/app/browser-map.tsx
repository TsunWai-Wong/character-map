"use client"

import dynamic from "next/dynamic"

// Drawn only in the browser, because the saved board is there.
const BrowserMap = dynamic(
  () => import("./character-map").then((module) => module.CharacterMap),
  { ssr: false }
)

export { BrowserMap }
