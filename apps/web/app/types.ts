import type { Node } from "@xyflow/react"
import type { LucideIcon } from "lucide-react"

import type { GraphNode } from "@workspace/shared/types"

export type Tool = "node" | "edge"

export type RoleIconGroup = {
  label: string
  icons: { name: string; icon: LucideIcon }[]
}

export type CharacterNodeType = Node<GraphNode["data"], "character">

export type ChatMessage = {
  id: string
  role: "user" | "agent"
  text: string
}

// The agent's answer, and the session to send the next message to.
export type AgentReply = {
  sessionId: string | null
  text: string
}

// A direction or an offset on the board, in flow units.
export type Vector = { x: number; y: number }
