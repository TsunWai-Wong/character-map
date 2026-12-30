"use client"

import { useRef, useState } from "react"
import { ReactFlowProvider } from "@xyflow/react"

import type { SavedBoard } from "@/lib/types"

import { AgentPanel } from "./agent-panel"
import { Board } from "./board"
import { ChatContext } from "./chat-context"
import { GlideProvider } from "./glide"
import { readGraph } from "./graph-state"
import { GroupsProvider } from "./groups"
import type { BoardHistory } from "./types"

// The board records each edit in the history, and the panel sends them to the
// agent with the next message.
function CharacterMap({
  initialBoard,
  suggestedQueries,
}: {
  initialBoard: SavedBoard
  suggestedQueries: string[]
}) {
  // Starts with the saved board, so its cards don't count as new edits.
  const historyRef = useRef<BoardHistory>({
    graph: readGraph(
      initialBoard.nodes,
      initialBoard.edges,
      initialBoard.groups
    ),
    by: "user",
    edits: [],
  })
  const [minimized, setMinimized] = useState(true)

  return (
    // Also around the panel, so the agent can change the board.
    <ReactFlowProvider>
      <GlideProvider>
        <GroupsProvider initialGroups={initialBoard.groups}>
          <ChatContext value={{ minimized, setMinimized }}>
            <Board initialBoard={initialBoard} historyRef={historyRef} />
            <AgentPanel
              suggestedQueries={suggestedQueries}
              historyRef={historyRef}
            />
          </ChatContext>
        </GroupsProvider>
      </GlideProvider>
    </ReactFlowProvider>
  )
}

export { CharacterMap }
