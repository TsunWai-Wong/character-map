import type { Edge } from "@xyflow/react"

import { CARD } from "./edge-curve"
import { chooseSides, edgeCost, outlineEdge } from "./edge-sides"
import type { CharacterNodeType, Vector } from "./types"

// Room for one card and the labels around it. Cards are placed in cells, then
// scaled to this.
const CELL = { width: CARD.width + 160, height: CARD.height + 130 }

// How far apart related cards should be, in cells.
const RELATION_LENGTH = 1.15

// Cards with no chain of relations between them are placed as if this many
// relations apart.
const UNRELATED = 3

// Each start gives another layout. The best one is kept.
const STARTS = 12

// Arranges the board as a network: related cards close together, and the cards
// with the most relations near the middle. The same board always gives the
// same result. With `fromCurrent`, the cards start from where they are now, so
// an arranged board changes little.
function arrange(
  nodes: CharacterNodeType[],
  edges: Edge[],
  fromCurrent = false
) {
  const steps = countSteps(nodes, edges)
  const starts = fromCurrent
    ? [currentSpots(nodes)]
    : Array.from({ length: STARTS }, (_, turn) => spiral(nodes.length, turn))
  let best = { nodes, cost: Infinity }
  for (const start of starts) {
    const spots = placeCards(steps, start)
    const placed = nodes.map((node, index) => ({
      ...node,
      position: {
        x: Math.round(spots[index]!.x * CELL.width),
        y: Math.round(spots[index]!.y * CELL.height),
      },
    }))
    const cost = layoutCost(placed, edges)
    if (cost < best.cost) best = { nodes: placed, cost }
  }
  return { nodes: best.nodes, edges: arrangeEdges(edges, best.nodes) }
}

// The number of relations on the shortest way between each two cards
// (Floyd-Warshall).
function countSteps(nodes: CharacterNodeType[], edges: Edge[]) {
  const related = new Set(
    edges.flatMap(({ source, target }) => [
      `${source} ${target}`,
      `${target} ${source}`,
    ])
  )
  const steps = nodes.map((a) =>
    nodes.map((b) => {
      if (a === b) return 0
      return related.has(`${a.id} ${b.id}`) ? 1 : Infinity
    })
  )
  for (const [middle, onward] of steps.entries())
    for (const row of steps)
      for (const [to, count] of row.entries())
        row[to] = Math.min(count, row[middle]! + onward[to]!)
  return steps.map((row) =>
    row.map((count) => (count === Infinity ? UNRELATED : count))
  )
}

// Where the cards are now, in cells.
function currentSpots(nodes: CharacterNodeType[]): Vector[] {
  return nodes.map(({ position }) => ({
    x: position.x / CELL.width,
    y: position.y / CELL.height,
  }))
}

// Places the cards on a spiral, in a different order for each turn.
function spiral(count: number, turn: number): Vector[] {
  return Array.from({ length: count }, (_, index) => {
    const angle = (2 * Math.PI * index * (2 * turn + 1)) / count + turn
    const radius = 1 + index / count
    return { x: Math.cos(angle) * radius, y: Math.sin(angle) * radius }
  })
}

// Stress majorization, as in Graphviz's neato: moves each card to where the
// others want it, over and over, until the distance between any two cards is
// about the number of relations between them.
function placeCards(steps: number[][], spots: Vector[]) {
  for (let round = 0; round < 100; round++)
    for (const [index, spot] of spots.entries()) {
      const sum = { x: 0, y: 0, weight: 0 }
      for (const [other, { x, y }] of spots.entries()) {
        if (other === index) continue
        const count = steps[index]![other]!
        const distance = Math.hypot(spot.x - x, spot.y - y) || 1
        const stretch = (count * RELATION_LENGTH) / distance
        const weight = 1 / count ** 2
        sum.x += weight * (x + (spot.x - x) * stretch)
        sum.y += weight * (y + (spot.y - y) * stretch)
        sum.weight += weight
      }
      if (!sum.weight) continue
      spot.x = sum.x / sum.weight
      spot.y = sum.y / sum.weight
    }
  return separate(spots)
}

// Pushes cards apart until each has a cell to itself.
function separate(spots: Vector[]) {
  for (let round = 0; round < 200; round++)
    for (const [index, a] of spots.entries())
      for (const b of spots.slice(0, index)) {
        const axis = Math.abs(a.x - b.x) > Math.abs(a.y - b.y) ? "x" : "y"
        const gap = a[axis] - b[axis]
        const push = Math.max(0, 1 - Math.abs(gap)) / 2
        a[axis] += gap < 0 ? -push : push
        b[axis] -= gap < 0 ? -push : push
      }
  return spots
}

// How bad a layout looks, with every edge as a straight line between its cards.
function layoutCost(nodes: CharacterNodeType[], edges: Edge[]) {
  const centres = new Map(nodes.map((node) => [node.id, node.position]))
  const outlines = edges.map((edge) => {
    const from = centres.get(edge.source)!
    const to = centres.get(edge.target)!
    const at = (t: number) => ({
      x: from.x + (to.x - from.x) * t,
      y: from.y + (to.y - from.y) * t,
    })
    return outlineEdge(edge, at, at(0.5))
  })
  return outlines.reduce(
    (cost, outline, index) =>
      cost + edgeCost(outline, outlines.slice(0, index), nodes),
    0
  )
}

// Each edge picks its sides around those already drawn, then twice more, now
// that all the others are there.
function arrangeEdges(edges: Edge[], nodes: CharacterNodeType[]) {
  let drawn: Edge[] = []
  for (let round = 0; round < 3; round++)
    for (const edge of edges)
      drawn = [
        ...drawn.filter((other) => other.id !== edge.id),
        chooseSides(edge, drawn, nodes),
      ]
  return drawn
}

export { arrange }
