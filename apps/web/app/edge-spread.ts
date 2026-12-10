import { Position, type Edge, type EdgeProps, type Node } from "@xyflow/react"

import type { Vector } from "./types"

// Space between the ends of edges that share a card side.
const SPACING = 20

// How far one end of an edge moves along its card side from the middle, where
// React Flow puts it. Ends that share a side are spread along it, ordered by
// where the card at each edge's other end is, so they don't cross there.
function endShift(
  edges: Edge[],
  nodes: Node[],
  edge: EdgeProps,
  end: "source" | "target"
): Vector {
  const nodeId = end === "source" ? edge.source : edge.target
  const handleId = end === "source" ? edge.sourceHandleId : edge.targetHandleId
  const position = end === "source" ? edge.sourcePosition : edge.targetPosition
  const axis =
    position === Position.Top || position === Position.Bottom ? "x" : "y"
  const at = (id: string) =>
    nodes.find((node) => node.id === id)?.position[axis] ?? 0
  const ends = edges.flatMap((other) => [
    ...(other.source === nodeId && other.sourceHandle === handleId
      ? [{ id: other.id, from: other.target }]
      : []),
    ...(other.target === nodeId && other.targetHandle === handleId
      ? [{ id: other.id, from: other.source }]
      : []),
  ])
  ends.sort((a, b) => at(a.from) - at(b.from) || a.id.localeCompare(b.id))
  const index = ends.findIndex((other) => other.id === edge.id)
  const shift = index < 0 ? 0 : (index - (ends.length - 1) / 2) * SPACING
  return axis === "x" ? { x: shift, y: 0 } : { x: 0, y: shift }
}

export { endShift }
