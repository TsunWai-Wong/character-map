"use client"

import { useRef } from "react"
import { ReactFlowProvider } from "@xyflow/react"

import { AgentPanel } from "./agent-panel"
import { Board } from "./board"
import { GlideProvider } from "./glide"
import { GraphTitle } from "./graph-title"
import { GroupsProvider } from "./groups"
import type { BoardHistory } from "./types"

// The board records each edit in the history, and the panel sends them to the
// agent with the next message.
function CharacterMap({ suggestedQueries }: { suggestedQueries: string[] }) {
  const historyRef = useRef<BoardHistory>({
    graph: { characters: {}, relations: {}, groups: {} },
    by: "user",
    edits: [],
  })

  return (
    // Also around the panel, so the agent can change the board.
    <ReactFlowProvider>
      <GlideProvider>
        <GroupsProvider>
          <Board historyRef={historyRef} />
          <GraphTitle initialTitle="Character map" />
          <AgentPanel
            suggestedQueries={suggestedQueries}
            historyRef={historyRef}
          />
        </GroupsProvider>
      </GlideProvider>
    </ReactFlowProvider>
  )
}

export { CharacterMap }
