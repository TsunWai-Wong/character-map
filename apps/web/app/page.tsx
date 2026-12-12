import { ReactFlowProvider } from "@xyflow/react"

import { SUGGESTED_QUERIES } from "@workspace/shared/mock-data"

import { AgentPanel } from "./agent-panel"
import { Board } from "./board"
import { GraphTitle } from "./graph-title"

export default function Page() {
  return (
    <main className="relative h-svh overflow-hidden bg-am-fill">
      {/* Also around the panel, so the agent can change the board. */}
      <ReactFlowProvider>
        <Board />
        <GraphTitle initialTitle="Character map" />
        <AgentPanel suggestedQueries={SUGGESTED_QUERIES} />
      </ReactFlowProvider>
    </main>
  )
}
