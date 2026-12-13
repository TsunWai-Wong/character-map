import type { Edge } from "@xyflow/react"

import { outlineCards, PADDING } from "./card-outline"
import { CARD } from "./edge-curve"
import { chooseSides, edgeCost, outlineEdge, turn } from "./edge-sides"
import type { CharacterNodeType, Group, Vector } from "./types"

// Room for one card and the labels around it. Cards are placed in cells, then
// scaled to this.
const CELL = { width: CARD.width + 160, height: CARD.height + 130 }

// How far apart related cards should be, in cells.
const RELATION_LENGTH = 1.15

// Cards with no chain of relations between them are placed as if this many
// relations apart.
const UNRELATED = 3

// Cards in the same group are placed as if at most this many relations apart.
const GROUPED = 1.5

// How far unrelated cards slide at a time, in cells.
const SLIDE = 0.1

// Each start gives another layout. The best one is kept.
const STARTS = 12

// Arranges the board as a network: related cards close together, and the cards
// with the most relations near the middle. The same board always gives the
// same result. Each group stays together, with the other cards outside it. With
// `fromCurrent`, the cards start from where they are now, so an arranged board
// changes little.
function arrange(
  nodes: CharacterNodeType[],
  edges: Edge[],
  groups: Group[],
  fromCurrent = false
) {
  const steps = countSteps(nodes, edges, groups)
  const blocks = splitBlocks(nodes, groups)
  const starts = fromCurrent
    ? [currentSpots(nodes)]
    : Array.from({ length: STARTS }, (_, turn) => spiral(nodes.length, turn))
  let best = { nodes, cost: Infinity }
  for (const start of starts) {
    const placed = moveCards(nodes, placeCards(steps, start, blocks))
    const cost = layoutCost(placed, edges) + groupsCost(placed, edges, groups)
    if (cost < best.cost) best = { nodes: placed, cost }
  }
  const cleared = clearOutlines(best.nodes, groups, blocks)
  const placed = closeGaps(cleared, edges, groups)
  return { nodes: placed, edges: arrangeEdges(edges, placed) }
}

// The number of relations on the shortest way between each two cards
// (Floyd-Warshall). Being in the same group also counts as a way.
function countSteps(
  nodes: CharacterNodeType[],
  edges: Edge[],
  groups: Group[]
) {
  const related = new Set(
    edges.flatMap(({ source, target }) => [
      `${source} ${target}`,
      `${target} ${source}`,
    ])
  )
  const steps = nodes.map((a) =>
    nodes.map((b) => {
      if (a === b) return 0
      if (related.has(`${a.id} ${b.id}`)) return 1
      const isGrouped = groups.some(
        ({ members }) => members.includes(a.id) && members.includes(b.id)
      )
      return isGrouped ? GROUPED : Infinity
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

// Splits the cards, by index, into blocks that are in exactly the same groups.
// A card without a group is a block of its own.
function splitBlocks(nodes: CharacterNodeType[], groups: Group[]) {
  const blocks = new Map<string, number[]>()
  for (const [index, { id }] of nodes.entries()) {
    const own = groups.filter(({ members }) => members.includes(id))
    const key = own.map((group) => group.id).join() || id
    blocks.set(key, [...(blocks.get(key) ?? []), index])
  }
  return [...blocks.values()]
}

// Where the cards are now, in cells.
function currentSpots(nodes: CharacterNodeType[]): Vector[] {
  return nodes.map(({ position }) => ({
    x: position.x / CELL.width,
    y: position.y / CELL.height,
  }))
}

// Puts the cards on these spots, which are in cells.
function moveCards(nodes: CharacterNodeType[], spots: Vector[]) {
  return nodes.map((node, index) => ({
    ...node,
    position: {
      x: Math.round(spots[index]!.x * CELL.width),
      y: Math.round(spots[index]!.y * CELL.height),
    },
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
// about the number of relations between them. Then clears the cards of each
// block from each other, and the blocks from each other.
function placeCards(steps: number[][], spots: Vector[], blocks: number[][]) {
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
  const placed = blocks.map((block) => block.map((index) => spots[index]!))
  for (const block of placed) separate(block.map((spot) => [spot]))
  separate(placed)
  return spots
}

// Pushes blocks of cards apart until no two share any of their cells.
function separate(blocks: Vector[][]) {
  for (let round = 0; round < 200; round++) {
    let moved = false
    for (const [index, a] of blocks.entries())
      for (const b of blocks.slice(0, index)) {
        const x = wayOut(a, b, "x")
        const y = wayOut(a, b, "y")
        const axis = Math.abs(x) < Math.abs(y) ? "x" : "y"
        const push = (axis === "x" ? x : y) / 2
        if (push) moved = true
        for (const spot of a) spot[axis] += push
        for (const spot of b) spot[axis] -= push
      }
    if (!moved) return
  }
}

// How far block a must move along an axis to clear block b, or 0 if it does.
function wayOut(a: Vector[], b: Vector[], axis: "x" | "y") {
  const from = a.map((spot) => spot[axis])
  const to = b.map((spot) => spot[axis])
  const up = Math.max(...to) + 1 - Math.min(...from)
  const down = Math.max(...from) + 1 - Math.min(...to)
  if (Math.min(up, down) <= 0) return 0
  return up <= down ? up : -down
}

// Moves the cards that lie under the outline of a group they are not in, with
// their block, one cell away from that group at a time until none is left.
// Groups that share cards need this: their blocks are clear of each other, but
// others can still be in between.
function clearOutlines(
  nodes: CharacterNodeType[],
  groups: Group[],
  blocks: number[][]
) {
  let cleared = nodes
  for (let round = 0; round < 100; round++) {
    const outsiders = findOutsiders(cleared, groups)
    if (!outsiders.length) break
    const spots = currentSpots(cleared)
    const placed = blocks.map((block) => block.map((index) => spots[index]!))
    for (const { index, away } of outsiders)
      for (const spot of placed.find((block) =>
        block.includes(spots[index]!)
      )!) {
        spot.x += away.x
        spot.y += away.y
      }
    separate(placed)
    cleared = moveCards(nodes, spots)
  }
  return cleared
}

// Slides the cards that nothing joins to the largest cluster towards it. Each
// cluster moves as one, and stops before it gets in the way.
function closeGaps(nodes: CharacterNodeType[], edges: Edge[], groups: Group[]) {
  const cost = layoutCost(nodes, edges)
  const [main = [], ...others] = splitClusters(nodes, edges, groups)
  let placed = nodes
  for (const cluster of others)
    for (let step = 0; step < 200; step++) {
      const spots = currentSpots(placed)
      const middle = (indexes: number[], axis: "x" | "y") =>
        average(indexes.map((index) => spots[index]![axis]))
      const x = middle(main, "x") - middle(cluster, "x")
      const y = middle(main, "y") - middle(cluster, "y")
      const distance = Math.hypot(x, y)
      if (distance < SLIDE) break
      const moving = cluster.map((index) => spots[index]!)
      for (const spot of moving) {
        spot.x += (x / distance) * SLIDE
        spot.y += (y / distance) * SLIDE
      }
      const isOnCard = spots.some(
        (spot) =>
          !moving.includes(spot) &&
          moving.some(
            (a) => wayOut([a], [spot], "x") && wayOut([a], [spot], "y")
          )
      )
      const next = moveCards(nodes, spots)
      if (isOnCard || findOutsiders(next, groups).length) break
      // Anything an edge runs into costs far more than 100.
      if (layoutCost(next, edges) > cost + 100) break
      placed = next
    }
  return placed
}

// Splits the cards, by index, into clusters that relations or groups join, the
// largest first.
function splitClusters(
  nodes: CharacterNodeType[],
  edges: Edge[],
  groups: Group[]
) {
  let clusters = nodes.map((_, index) => [index])
  const links = [
    ...edges.map(({ source, target }) => [source, target]),
    ...groups.map(({ members }) => members),
  ]
  for (const link of links) {
    const joined = clusters.filter((cluster) =>
      cluster.some((index) => link.includes(nodes[index]!.id))
    )
    const rest = clusters.filter((cluster) => !joined.includes(cluster))
    clusters = [joined.flat(), ...rest]
  }
  return clusters
    .filter((cluster) => cluster.length)
    .sort((a, b) => b.length - a.length)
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

// How bad a layout is for the groups. They can push the main cards outwards, so
// this also keeps those near the middle.
function groupsCost(
  nodes: CharacterNodeType[],
  edges: Edge[],
  groups: Group[]
) {
  if (!groups.length) return 0
  return (
    20000 * findOutsiders(nodes, groups).length +
    3000 * edges.length * offCentre(nodes, edges)
  )
}

// The cards that lie under the outline of a group they are not in, by index,
// and the direction away from that group.
function findOutsiders(nodes: CharacterNodeType[], groups: Group[]) {
  // With cards of twice the size, an outline holds the centre of every card
  // that touches the real one.
  const size = { width: 2 * CARD.width, height: 2 * CARD.height }
  return groups.flatMap(({ members }) => {
    const centres = nodes
      .filter(({ id }) => members.includes(id))
      .map(({ position }) => position)
    if (!centres.length) return []
    const outline = outlineCards(centres, PADDING, size)
    return nodes.flatMap(({ id, position }, index) => {
      const isUnder = outline.every(
        (b, i) => turn(outline.at(i - 1)!, b, position) >= 0
      )
      if (members.includes(id) || !isUnder) return []
      const x = position.x - average(centres.map((centre) => centre.x))
      const y = position.y - average(centres.map((centre) => centre.y))
      const distance = Math.hypot(x, y) || 1
      return [{ index, away: { x: x / distance, y: y / distance } }]
    })
  })
}

function average(values: number[]) {
  return values.reduce((sum, value) => sum + value, 0) / values.length
}

// How far the main cards, the three with the most relations, are from the
// middle: 0 is right there, and 1 is as far as the farthest card.
function offCentre(nodes: CharacterNodeType[], edges: Edge[]) {
  const middle = (axis: "x" | "y") => {
    const places = nodes.map(({ position }) => position[axis])
    return (Math.min(...places) + Math.max(...places)) / 2
  }
  const [x, y] = [middle("x"), middle("y")]
  const cards = nodes.map(({ id, position }) => ({
    distance: Math.hypot(position.x - x, position.y - y),
    relations: edges.filter(({ source, target }) =>
      [source, target].includes(id)
    ).length,
  }))
  const farthest = Math.max(...cards.map(({ distance }) => distance)) || 1
  const main = cards.sort((a, b) => b.relations - a.relations).slice(0, 3)
  return average(main.map(({ distance }) => distance)) / farthest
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
