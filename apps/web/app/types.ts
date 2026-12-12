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

// A line in the chat. A step is a tool call the agent finished, such as
// "Read the plot of Dark".
export type ChatMessage = {
  id: string
  role: "user" | "agent" | "step"
  text: string
}

// The `context_usage` event after each model call: that call's total tokens
// and the model's token budget.
export type ContextUsage = { used: number; window: number }

// A direction or an offset on the board, in flow units.
export type Vector = { x: number; y: number }
