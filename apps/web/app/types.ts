import type { Node } from "@xyflow/react"
import type { LucideIcon } from "lucide-react"

export type Tool = "node" | "edge"

export type RoleIconGroup = {
  label: string
  icons: { name: string; icon: LucideIcon }[]
}

export type Character = { name: string; role?: string; image?: string }

// The source and target are character ids.
export type Relation = { source: string; target: string; label?: string }

// The graph the board and the agent share, by id. The server's copy is in
// apps/api/gen_ui/graph.py.
export type GraphState = {
  characters: Record<string, Character>
  relations: Record<string, Relation>
}

export type CharacterNodeType = Node<Character, "character">

// One thing the agent does during a run. `doing` describes it until it is done,
// such as "Reading the plot of Dark", and `done` after, "Read the plot of Dark".
export type Step = {
  id: string
  kind: "thinking" | "plot" | "tool" | "board"
  status: "active" | "done" | "failed"
  doing: string
  done: string
}

// An entry in the chat. Each run has one work log, above the agent's reply.
export type ChatMessage =
  | { id: string; role: "user" | "agent"; text: string }
  | { id: string; role: "work"; steps: Step[] }

// The `context_usage` event after each model call: that call's total tokens
// and the model's token budget.
export type ContextUsage = { used: number; window: number }

// A direction or an offset on the board, in flow units.
export type Vector = { x: number; y: number }
