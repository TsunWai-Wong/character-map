import { CARD } from "./edge-curve"
import { turn } from "./edge-sides"
import type { CharacterNodeType, Group, Vector } from "./types"

// Space between the cards of a group and its border.
const PADDING = 28

// Points around each card, 8 for each of its round corners.
const POINTS = 32

// The tight outline around cards, this far from them: the convex hull of the
// points around each (Andrew's monotone chain).
function outlineCards(
  centres: Vector[],
  padding: number,
  { width, height } = CARD
): Vector[] {
  const points = centres
    .flatMap(({ x, y }) =>
      Array.from({ length: POINTS }, (_, index) => {
        const angle = (2 * Math.PI * (index + 0.5)) / POINTS
        const across = Math.cos(angle)
        const down = Math.sin(angle)
        return {
          x: x + (Math.sign(across) * width) / 2 + across * padding,
          y: y + (Math.sign(down) * height) / 2 + down * padding,
        }
      })
    )
    .sort((a, b) => a.x - b.x || a.y - b.y)
  return [...halfHull(points), ...halfHull(points.reverse())]
}

// One side of the hull, from the first point to just before the last.
function halfHull(points: Vector[]) {
  const hull: Vector[] = []
  for (const point of points) {
    while (hull.length > 1 && turn(hull.at(-2)!, hull.at(-1)!, point) <= 0)
      hull.pop()
    hull.push(point)
  }
  return hull.slice(0, -1)
}

function isInside(point: Vector, outline: Vector[]) {
  return (
    outline.length > 0 &&
    outline.every((b, index) => turn(outline.at(index - 1)!, b, point) >= 0)
  )
}

// The group whose outline a point is in. Where they overlap, the one with the
// fewest members.
function findGroupAt(
  point: Vector,
  groups: Group[],
  nodes: CharacterNodeType[]
) {
  return groups
    .filter(({ members }) => {
      const cards = nodes.filter(({ id }) => members.includes(id))
      const centres = cards.map(({ position }) => position)
      return isInside(point, outlineCards(centres, PADDING))
    })
    .sort((a, b) => a.members.length - b.members.length)[0]
}

export { findGroupAt, isInside, outlineCards, PADDING }
