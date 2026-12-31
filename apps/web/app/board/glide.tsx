import { createContext, useState, type ReactNode } from "react"
import type { Edge } from "@xyflow/react"

import { CARD, edgeCurve } from "./edge-curve"
import type { CharacterNodeType, Curve, Glide, Vector } from "./types"

// How long the cards and edges take to reach their new places.
const GLIDE_MS = 500

// The glide that is under way, if any. It only changes how the board is drawn:
// the nodes and edges have their new places from the start.
const GlideContext = createContext<{
  glide: Glide | null
  setGlide: (glide: Glide | null) => void
}>({ glide: null, setGlide: () => {} })

// Holds the glide outside the board, so each step draws only the cards and
// edges again.
function GlideProvider({ children }: { children: ReactNode }) {
  const [glide, setGlide] = useState<Glide | null>(null)
  return <GlideContext value={{ glide, setGlide }}>{children}</GlideContext>
}

// Glides from these places to the new ones. `setGlide` gets each step, then
// null at the end.
function startGlide(
  nodes: CharacterNodeType[],
  edges: Edge[],
  setGlide: (glide: Glide | null) => void
) {
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return
  const from = {
    cards: new Map(
      nodes.map(({ id, position: { x, y } }) => [
        id,
        { x: x - CARD.width / 2, y: y - CARD.height / 2 },
      ])
    ),
    curves: new Map(
      edges.map((edge) => [edge.id, edgeCurve(edge, edges, nodes)])
    ),
  }
  let start: number | undefined
  function step() {
    // Not the time requestAnimationFrame gives: for the first frame, that can
    // be from before the board was arranged, which takes a moment.
    const now = performance.now()
    start ??= now
    const left = 1 - (now - start) / GLIDE_MS
    if (left <= 0) return setGlide(null)
    // Slow at both ends, the same as React Flow's fitView.
    const remaining = left > 0.5 ? 1 - 4 * (1 - left) ** 3 : (2 * left) ** 3 / 2
    setGlide({ ...from, remaining })
    requestAnimationFrame(step)
  }
  setGlide({ ...from, remaining: 1 })
  requestAnimationFrame(step)
}

// A curve on its way from where it was.
function glideCurve(curve: Curve, from: Curve, remaining: number): Curve {
  const blend = (to: Vector, was: Vector) => ({
    x: to.x + (was.x - to.x) * remaining,
    y: to.y + (was.y - to.y) * remaining,
  })
  return {
    source: blend(curve.source, from.source),
    c1: blend(curve.c1, from.c1),
    c2: blend(curve.c2, from.c2),
    target: blend(curve.target, from.target),
    label: blend(curve.label, from.label),
  }
}

export { GLIDE_MS, glideCurve, GlideContext, GlideProvider, startGlide }
