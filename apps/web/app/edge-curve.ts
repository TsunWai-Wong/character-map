import { Position, type Edge, type Node } from "@xyflow/react"

import type { Vector } from "./types"

// The size of a card, as set in character-node.tsx.
const CARD = { width: 288, height: 128 }

// Edges end this far from a card, at the outer side of its connection dots.
const GAP = 5

// Space between the ends of edges that share a card side.
const SPACING = 20

// The way out of each side of a card. The sides are also the handle ids.
const OUTWARD = {
  [Position.Top]: { x: 0, y: -1 },
  [Position.Right]: { x: 1, y: 0 },
  [Position.Bottom]: { x: 0, y: 1 },
  [Position.Left]: { x: -1, y: 0 },
}

// A curve from one card side to another. `edges` includes the edge itself.
function edgeCurve(edge: Edge, edges: Edge[], nodes: Node[]) {
  const source = edgeEnd(edge, edges, nodes, "source")
  const target = edgeEnd(edge, edges, nodes, "target")
  // Both ends head straight out of their side before bending, further on
  // longer edges, so ends on the same side still curve round, not hug cards.
  const reach = Math.max(
    40,
    0.35 * Math.hypot(target.x - source.x, target.y - source.y)
  )
  const c1 = moveOut(source, reach)
  const c2 = moveOut(target, reach)
  // The point some way along the curve, from 0 at the source to 1.
  const at = (t: number): Vector => {
    const blend = (axis: "x" | "y") =>
      (1 - t) ** 3 * source[axis] +
      3 * (1 - t) ** 2 * t * c1[axis] +
      3 * (1 - t) * t ** 2 * c2[axis] +
      t ** 3 * target[axis]
    return { x: blend("x"), y: blend("y") }
  }
  return {
    source,
    target,
    path: `M ${source.x},${source.y} C ${c1.x},${c1.y} ${c2.x},${c2.y} ${target.x},${target.y}`,
    at,
    label: at(labelPlace(edge, edges)),
  }
}

// Where an edge meets a card. Ends that share a side are spread along it,
// ordered by where the card at each edge's other end is, so they don't cross
// there.
function edgeEnd(
  edge: Edge,
  edges: Edge[],
  nodes: Node[],
  end: "source" | "target"
) {
  const nodeId = edge[end]
  const side = edge[`${end}Handle`] as Position
  const outward = OUTWARD[side]
  const axis = outward.x === 0 ? "x" : "y"
  const centre = (id: string) =>
    nodes.find((node) => node.id === id)?.position ?? { x: 0, y: 0 }
  const ends = edges.flatMap((other) => [
    ...(other.source === nodeId && other.sourceHandle === side
      ? [{ id: other.id, from: other.target }]
      : []),
    ...(other.target === nodeId && other.targetHandle === side
      ? [{ id: other.id, from: other.source }]
      : []),
  ])
  // Edges between the same two cards are in clockwise order at one card and
  // anticlockwise at the other, so they don't cross either.
  const clockwise = outward.x - outward.y
  ends.sort(
    (a, b) =>
      centre(a.from)[axis] - centre(b.from)[axis] ||
      a.from.localeCompare(b.from) ||
      a.id.localeCompare(b.id) * (nodeId < a.from ? clockwise : -clockwise)
  )
  const index = ends.findIndex((other) => other.id === edge.id)
  const offset = index < 0 ? 0 : (index - (ends.length - 1) / 2) * SPACING
  const shift = axis === "x" ? { x: offset, y: 0 } : { x: 0, y: offset }
  const { x, y } = centre(nodeId)
  return {
    x: x + outward.x * (CARD.width / 2 + GAP) + shift.x,
    y: y + outward.y * (CARD.height / 2 + GAP) + shift.y,
    outward,
    shift,
  }
}

function moveOut(
  { x, y, outward }: Vector & { outward: Vector },
  distance: number
): Vector {
  return { x: x + outward.x * distance, y: y + outward.y * distance }
}

// How far along its curve an edge's label sits, from 0 to 1: halfway, or spread
// out when several edges join the same sides of the same two cards.
function labelPlace(edge: Edge, edges: Edge[]) {
  const ends = ({ source, sourceHandle, target, targetHandle }: Edge) =>
    [source + sourceHandle, target + targetHandle].sort().join()
  const own = ends(edge)
  const twins = edges.filter((other) => ends(other) === own)
  const before = twins.filter((other) => other.id < edge.id).length
  const place = (before + 1) / (twins.length + 1)
  // These edges can run either way, so always measure from the same card.
  return edge.source < edge.target ? place : 1 - place
}

export { CARD, edgeCurve }
