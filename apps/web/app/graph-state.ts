import type { Context, JsonPatchOperation } from "@ag-ui/client"
import type { Edge, ReactFlowInstance } from "@xyflow/react"

import { chooseSides } from "./edge-sides"
import type { CharacterNodeType, GraphState, Relation, Vector } from "./types"
import { FIT_VIEW_OPTIONS } from "./zoom-bar"

type Flow = ReactFlowInstance<CharacterNodeType>

const CARDS_PER_ROW = 5
// From the centre of one card to the next, leaving room for relation labels.
const COLUMN_WIDTH = 320
const ROW_HEIGHT = 240

// The board as the agent sees it, without positions.
function readGraph(nodes: CharacterNodeType[], edges: Edge[]): GraphState {
  return {
    characters: Object.fromEntries(nodes.map((node) => [node.id, node.data])),
    relations: Object.fromEntries(
      edges.map(({ id, source, target, label }) => [
        id,
        { source, target, label: label as string | undefined },
      ])
    ),
  }
}

// Whether another edge already goes from the same card to the same card. Two
// characters have at most one relation each way.
function isTaken(
  { id, source, target }: { id?: string; source: string; target: string },
  edges: Edge[]
) {
  return edges.some(
    (edge) => edge.id !== id && edge.source === source && edge.target === target
  )
}

// What the user has selected, which the graph doesn't show.
function readSelection(flow: Flow): Context[] {
  const ids = [...flow.getNodes(), ...flow.getEdges()]
    .filter((item) => item.selected)
    .map((item) => item.id)
  return ids.length
    ? [{ description: "Selected on the board", value: ids.join(", ") }]
    : []
}

// Returns a function that gives each new card its place, in rows below the
// cards already on the board.
function placeBelow(nodes: CharacterNodeType[]): () => Vector {
  const left = Math.min(...nodes.map((node) => node.position.x))
  const bottom = Math.max(...nodes.map((node) => node.position.y))
  const start = nodes.length
    ? { x: left, y: bottom + ROW_HEIGHT }
    : { x: 0, y: 0 }
  let placed = 0
  return () => {
    const column = placed % CARDS_PER_ROW
    const row = Math.floor(placed / CARDS_PER_ROW)
    placed += 1
    return {
      x: start.x + column * COLUMN_WIDTH,
      y: start.y + row * ROW_HEIGHT,
    }
  }
}

// Applies one of the agent's edits to the board, except where the user changed
// the same thing during the run. `seen` is the graph as the agent knows it, so
// any difference from the board is the user's.
function applyEdit(
  flow: Flow,
  seen: GraphState,
  changes: JsonPatchOperation[],
  nextPosition: () => Vector
) {
  const board = readGraph(flow.getNodes(), flow.getEdges())
  const isUserEdited = ({ op, path }: JsonPatchOperation) => {
    const [, kind, id = "", field] = path.split("/")
    const key = kind as keyof GraphState
    const mine: Record<string, unknown> = board[key][id] ?? {}
    const theirs: Record<string, unknown> = seen[key][id] ?? {}
    const fields = op === "remove" ? Object.keys(mine) : field ? [field] : []
    return fields.some((name) => mine[name] !== theirs[name])
  }

  // A card is removed together with its relations, so keep all or none.
  if (changes.some((change) => change.op === "remove" && isUserEdited(change)))
    return
  for (const change of changes)
    if (!isUserEdited(change)) applyChange(flow, change, nextPosition)
}

// Applies one change to the board. Its path names the item, such as
// /characters/walter-white-3f2a9c, or one field of it. Changes to an item the
// user deleted do nothing.
function applyChange(
  flow: Flow,
  change: JsonPatchOperation,
  nextPosition: () => Vector
) {
  const [, kind, id = "", field] = change.path.split("/")
  const isCharacter = kind === "characters"

  if (change.op === "remove") {
    // Removing a card also removes its relations. deleteElements would finish
    // too late for the history to see this as the agent's edit.
    flow.setNodes((nodes) => nodes.filter((node) => node.id !== id))
    flow.setEdges((edges) =>
      edges.filter((edge) => ![edge.id, edge.source, edge.target].includes(id))
    )
  } else if (change.op === "add") {
    if (field && isCharacter) flow.updateNodeData(id, { [field]: change.value })
    else if (field) flow.updateEdge(id, { [field]: change.value })
    else if (isCharacter) {
      flow.addNodes({
        id,
        type: "character",
        position: nextPosition(),
        data: change.value,
      })
      flow.fitView({ ...FIT_VIEW_OPTIONS, duration: 300 })
    } else addRelation(flow, id, change.value)
  }
}

// Draws a relation, unless the user deleted either of its cards or drew the
// same one.
function addRelation(flow: Flow, id: string, relation: Relation) {
  if (!flow.getNode(relation.source) || !flow.getNode(relation.target)) return
  const edge = { id, ...relation }
  if (isTaken(edge, flow.getEdges())) return
  flow.addEdges(chooseSides(edge, flow.getEdges(), flow.getNodes()))
}

export { applyEdit, isTaken, placeBelow, readGraph, readSelection }
