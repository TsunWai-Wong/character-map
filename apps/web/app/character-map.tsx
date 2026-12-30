"use client"

import { useRef, useState } from "react"
import { ReactFlowProvider } from "@xyflow/react"

import { AgentPanel } from "./agent-panel"
import { Board } from "./board"
import { GlideProvider } from "./glide"
import { readGraph } from "./graph-state"
import { GraphTitle } from "./graph-title"
import { GroupsProvider } from "./groups"
import { loadBoard } from "./saved-board"
import type { BoardHistory } from "./types"

// The board records each edit in the history, and the panel sends them to the
// agent with the next message.
function CharacterMap({ suggestedQueries }: { suggestedQueries: string[] }) {
  const [saved] = useState(loadBoard)
  // Starts with the saved board, so its cards don't count as new edits.
  const historyRef = useRef<BoardHistory>({
    graph: readGraph(saved.nodes, saved.edges, saved.groups),
    by: "user",
    edits: [],
  })

  return (
    // Also around the panel, so the agent can change the board.
    <ReactFlowProvider>
      <GlideProvider>
        <GroupsProvider initialGroups={saved.groups}>
          <Board initialBoard={saved} historyRef={historyRef} />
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
