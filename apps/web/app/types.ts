import type { Node } from "@xyflow/react"
import type { LucideIcon } from "lucide-react"

import type { GraphNode } from "@workspace/shared/types"

export type Tool = "node" | "edge"

export type RoleIconGroup = {
  label: string
  icons: { name: string; icon: LucideIcon }[]
}

export type CharacterNodeType = Node<GraphNode["data"], "character">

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
