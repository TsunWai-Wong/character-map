import type { Edge } from "@xyflow/react"

import type { CharacterNodeType, Group } from "@/app/board/types"

// A board as it is kept in the browser. Its times are in milliseconds.
export type SavedBoard = {
  id: string
  name: string
  createdAt: number
  editedAt: number
  nodes: CharacterNodeType[]
  edges: Edge[]
  groups: Group[]
}

// A board in a list, with only the number of its characters, edges and groups.
export type BoardSummary = {
  id: string
  name: string
  createdAt: number
  editedAt: number
  characters: number
  edges: number
  groups: number
}
