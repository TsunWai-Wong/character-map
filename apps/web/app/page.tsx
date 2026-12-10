import { ReactFlowProvider } from "@xyflow/react"

import {
  CHAT_TITLE,
  CONTEXT_WINDOW_TOKENS,
  GRAPH,
  SUGGESTED_QUERIES,
} from "@workspace/shared/mock-data"

import { AgentPanel } from "./agent-panel"
import { Board } from "./board"
import { GraphTitle } from "./graph-title"

export default function Page() {
  return (
    <main className="relative h-svh overflow-hidden bg-am-fill">
      <ReactFlowProvider>
        <Board initialNodes={GRAPH.nodes} initialEdges={GRAPH.edges} />
      </ReactFlowProvider>
      <GraphTitle initialTitle={GRAPH.title} />
      <AgentPanel
        chatTitle={CHAT_TITLE}
        contextWindow={CONTEXT_WINDOW_TOKENS}
        suggestedQueries={SUGGESTED_QUERIES}
      />
    </main>
  )
}
