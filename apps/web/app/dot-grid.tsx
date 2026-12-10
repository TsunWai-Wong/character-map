import { Background, useViewport } from "@xyflow/react"

const GAP = 32 // px between dots at 100% zoom
const DOT_SIZE = 2 // px on screen, at every zoom level
const DOT_COLOR = "#acacb2"

// Miro-style grid: one uniform grid of dots at every zoom level. The dots keep
// their on-screen size, and the spacing doubles or halves as you zoom so it
// stays between about 23 and 45px on screen.
function DotGrid() {
  const { zoom } = useViewport()
  const level = 2 ** Math.round(-Math.log2(zoom))

  return (
    <Background gap={GAP * level} size={DOT_SIZE / zoom} color={DOT_COLOR} />
  )
}

export { DotGrid }
