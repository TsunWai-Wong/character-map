import { SUGGESTED_QUERIES } from "@workspace/shared/mock-data"

import { BrowserMap } from "./browser-map"

export default function Page() {
  return (
    <main className="flex h-svh overflow-hidden bg-am-fill">
      <BrowserMap suggestedQueries={SUGGESTED_QUERIES} />
    </main>
  )
}
