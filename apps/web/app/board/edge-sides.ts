import { Position, type Edge, type Node } from "@xyflow/react"

import { CARD, edgeCurve } from "./edge-curve"
import type { Vector } from "./types"

// Space to keep clear around cards and labels.
const MARGIN = 8

// A box on the board, placed by its centre.
type Box = Vector & { width: number; height: number }

// What an edge takes up on the board: points along its line, the box around
// them, and its label.
type Outline = { points: Vector[]; bounds: Box; label: Box }

// Picks the card sides an edge joins: the shortest way that stays clear of the
// cards and of the other edges.
function chooseSides(edge: Edge, edges: Edge[], nodes: Node[]): Edge {
  const others = edges.filter((other) => other.id !== edge.id)
  const outlines = others.map((other) => outlineCurve(other, others, nodes))
  // Edges between the same two cards move their labels to make room, so they
  // are outlined again for each option.
  const cards = [edge.source, edge.target]
  const isTwin = ({ source, target }: Edge) =>
    cards.includes(source) && cards.includes(target)
  let best = { edge, cost: Infinity }
  for (const sourceHandle of Object.values(Position))
    for (const targetHandle of Object.values(Position)) {
      const option = { ...edge, sourceHandle, targetHandle }
      const all = [...others, option]
      const around = outlines.map((outline, index) =>
        isTwin(others[index]!)
          ? outlineCurve(others[index]!, all, nodes)
          : outline
      )
      const cost = edgeCost(outlineCurve(option, all, nodes), around, nodes)
      if (cost < best.cost) best = { edge: option, cost }
    }
  return best.edge
}

function outlineCurve(edge: Edge, edges: Edge[], nodes: Node[]) {
  const { at, label } = edgeCurve(edge, edges, nodes)
  return outlineEdge(edge, at, label)
}

// `at` gives the point some way along the edge, from 0 to 1.
function outlineEdge(
  edge: Edge,
  at: (t: number) => Vector,
  label: Vector
): Outline {
  const text = typeof edge.label === "string" ? edge.label : ""
  const points = Array.from({ length: 13 }, (_, index) => at(index / 12))
  const xs = points.map((point) => point.x)
  const ys = points.map((point) => point.y)
  const [left, right] = [Math.min(...xs), Math.max(...xs)]
  const [top, bottom] = [Math.min(...ys), Math.max(...ys)]
  return {
    points,
    bounds: {
      x: (left + right) / 2,
      y: (top + bottom) / 2,
      width: right - left,
      height: bottom - top,
    },
    // About the size it has in labeled-edge.tsx.
    label: {
      ...label,
      width: Math.max(40, text.length * 7.6 + 14),
      height: 26,
    },
  }
}

// How bad an edge looks: its length, and far more for anything it runs into.
function edgeCost(
  { points, bounds, label }: Outline,
  others: Outline[],
  nodes: Node[]
) {
  let cost = 0
  points.reduce((from, to) => {
    cost += Math.hypot(to.x - from.x, to.y - from.y)
    return to
  })
  for (const { position } of nodes) {
    const card = { ...position, ...CARD }
    if (overlaps(label, card)) cost += 3000
    // The ends are always close to a card.
    if (points.slice(1, -1).some((point) => overlaps(point, card))) cost += 2000
  }
  for (const other of others) {
    if (overlaps(label, other.label)) cost += 2000
    // Most edges are far apart, and checking their boxes first is quick.
    if (overlaps(bounds, other.bounds) && crosses(points, other.points))
      cost += 500
  }
  return cost
}

function overlaps(a: Vector & Partial<Box>, b: Box) {
  const { width = 0, height = 0 } = a
  return (
    Math.abs(a.x - b.x) < (width + b.width) / 2 + MARGIN &&
    Math.abs(a.y - b.y) < (height + b.height) / 2 + MARGIN
  )
}

// Whether any stretch of one line crosses any stretch of the other.
function crosses(line: Vector[], other: Vector[]) {
  return line.some((b, i) => {
    const a = line[i - 1]
    return (
      a &&
      other.some((d, j) => {
        const c = other[j - 1]
        return (
          c &&
          turn(a, b, c) * turn(a, b, d) < 0 &&
          turn(c, d, a) * turn(c, d, b) < 0
        )
      })
    )
  })
}

// Positive if c is on one side of the line from a to b, negative on the other.
function turn(a: Vector, b: Vector, c: Vector) {
  return (b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x)
}

export { chooseSides, edgeCost, outlineEdge, turn }
