import { useLayoutEffect, useRef } from "react"
import { Move } from "lucide-react"

import type { Vector } from "./types"

// React Flow's grab area at each end of an edge is a circle this big, centred
// this far out along the line from the end (board.tsx sets reconnectRadius).
const GRIP_RADIUS = 9

// How far the dot sits from the centre of the grab area, beside the line.
const BESIDE = 24

// One end of an edge: a blue move dot that board.css shows while the end's
// grab area is hovered. It sits beside the grab area, not on it, so the
// pointer doesn't cover it: to the right of an end on a card's top or bottom,
// above an end on a card's left or right.
function EdgeGrip({
  end,
  x,
  y,
  outward,
  shift,
}: {
  end: "source" | "target"
  x: number
  y: number
  outward: Vector
  // How far the end was moved along its side (see edge-spread.ts).
  shift: Vector
}) {
  // React Flow draws the grab area at the middle of the side, so pass the
  // shift to board.css, which moves it to the end. The edge's wrapper <g>,
  // which React Flow renders, is this element's parent.
  const ref = useRef<SVGGElement>(null)
  useLayoutEffect(() => {
    ref.current?.parentElement?.style.setProperty(
      `--${end}-shift`,
      `${shift.x}px ${shift.y}px`
    )
  }, [end, shift.x, shift.y])
  const along = outward.x === 0 ? { x: 1, y: 0 } : { x: 0, y: -1 }
  // A little further out than the grab area's centre, clear of the card's
  // hover halo.
  const dotX = x + outward.x * (GRIP_RADIUS + 4) + along.x * BESIDE
  const dotY = y + outward.y * (GRIP_RADIUS + 4) + along.y * BESIDE
  return (
    <g
      ref={ref}
      className={`edge-grip edge-grip-${end}`}
      transform={`translate(${dotX} ${dotY})`}
    >
      <circle
        r={8}
        strokeWidth={1.5}
        className="fill-am-blue stroke-white drop-shadow-sm"
      />
      <Move x={-5} y={-5} size={10} strokeWidth={2.5} className="text-white" />
    </g>
  )
}

export { EdgeGrip, GRIP_RADIUS }
