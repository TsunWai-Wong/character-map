import type { Edge, Node } from "@xyflow/react"
import type { LucideIcon } from "lucide-react"

export type Tool = "node" | "edge" | "group"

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
  groups: Record<string, Omit<Group, "id">>
}

type GraphItem = Character | Relation | Omit<Group, "id">

export type CharacterNodeType = Node<Character, "character">

export type GroupColor =
  "blue" | "green" | "purple" | "gold" | "pink" | "teal" | "red" | "brown"

// Characters that belong together. The members are character ids, and a
// character can be in several groups.
export type Group = {
  id: string
  name: string
  color: GroupColor
  members: string[]
}

// The board as it is kept in the browser.
export type SavedBoard = {
  nodes: CharacterNodeType[]
  edges: Edge[]
  groups: Group[]
}

// One edit of the board. An item it added has no `before`, and one it removed
// has no `after`. The server's copy is in apps/api/gen_ui/graph.py.
export type Edit = {
  by: "user" | "agent"
  at: number
  changes: {
    id: string
    before?: GraphItem
    after?: GraphItem
  }[]
}

// The board at the latest edit, who is editing it now, and the edits the agent
// has not read yet.
export type BoardHistory = {
  graph: GraphState
  by: Edit["by"]
  edits: Edit[]
}

// One thing the agent does during a run. `doing` describes it until it is done,
// such as "Reading the plot of Dark", and `done` after, "Read the plot of Dark".
// The server sends some itself, as `work_step` events, so `kind` can be new.
export type Step = {
  id: string
  kind: string
  status: "active" | "done" | "failed"
  doing: string
  done: string
}

// Something the agent wants to remove from the board, if the user agrees.
export type Removal = { kind: "character" | "group"; name: string }

// A file in the message box. Its upload starts when it is attached, and gives
// its document id on the server. `error` says why it failed.
export type Attachment = {
  id: string
  file: File
  upload: Promise<string>
  status: "uploading" | "ready" | "failed"
  error?: string
}

// An entry in the chat. Each run has one work log, above the agent's reply. A
// warning comes from the app.
export type ChatMessage =
  | { id: string; role: "user"; text: string; files: File[] }
  | { id: string; role: "agent" | "warning"; text: string }
  | { id: string; role: "work"; steps: Step[] }

// What the AG-UI client throws when a request fails. If the server answered
// with an HTTP error, `status` is its code and `payload.detail` its reason. With
// no `status`, the server never answered, or its stream broke.
export type RequestFailure = { status?: number; payload?: { detail?: unknown } }

// The `context_usage` event after each model call: that call's total tokens
// and the model's token budget.
export type ContextUsage = { used: number; window: number }

// Whether the agent needs a ChatGPT login, and whose it has. The server's copy
// is in apps/api/src/login_routes.py.
export type LoginStatus = {
  required: boolean
  signed_in: boolean
  email: string | null
}

// A direction or an offset on the board, in flow units.
export type Vector = { x: number; y: number }

// An edge's line: its two ends, the two points it bends towards, and where its
// label sits.
export type Curve = {
  source: Vector
  c1: Vector
  c2: Vector
  target: Vector
  label: Vector
}

// Cards and edges on their way to new places: where each one was, by id, and
// how much of the way remains, from 1 to 0. A card's place is its top left.
export type Glide = {
  cards: Map<string, Vector>
  curves: Map<string, Curve>
  remaining: number
}
