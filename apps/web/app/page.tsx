import { SUGGESTED_QUERIES } from "@workspace/shared/mock-data"

import { CharacterMap } from "./character-map"

export default function Page() {
  return (
    <main className="relative h-svh overflow-hidden bg-am-fill">
      <CharacterMap suggestedQueries={SUGGESTED_QUERIES} />
    </main>
  )
}
