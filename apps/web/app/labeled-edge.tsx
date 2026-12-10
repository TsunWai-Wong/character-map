import { use } from "react"
import {
  BaseEdge,
  EdgeLabelRenderer,
  Position,
  useEdges,
  useNodes,
  useReactFlow,
  type EdgeProps,
} from "@xyflow/react"

import { cn } from "@workspace/ui/lib/utils"

import { EdgeGrip } from "./edge-grip"
import { endShift } from "./edge-spread"
import { HoveredEdgeContext } from "./hovered-edge-context"

// The way out of each side of a card.
const OUTWARD = {
  [Position.Top]: { x: 0, y: -1 },
  [Position.Right]: { x: 1, y: 0 },
  [Position.Bottom]: { x: 0, y: 1 },
  [Position.Left]: { x: -1, y: 0 },
}

// A curve from one card side to another, with an arrow and an editable label
// in the middle. Either end can be dragged to another side (see onReconnect in
// board.tsx). An empty label shows while the edge is hovered, as a prompt to
// name it, and while it is selected (clicking the label selects the edge), so
// it stays up while typing. React counts the label as part of the edge for
// hover, as it renders from here. Labels sit above z-index 1000, where React
// Flow lifts a selected card and its edges.
function LabeledEdge(props: EdgeProps) {
  const { id, label, selected, style, sourcePosition, targetPosition } = props
  const { updateEdge } = useReactFlow()
  // Ends that share a card side are spread along it, not all at its middle.
  const edges = useEdges()
  const nodes = useNodes()
  const sourceShift = endShift(edges, nodes, props, "source")
  const targetShift = endShift(edges, nodes, props, "target")
  const sourceX = props.sourceX + sourceShift.x
  const sourceY = props.sourceY + sourceShift.y
  const targetX = props.targetX + targetShift.x
  const targetY = props.targetY + targetShift.y
  // Both ends head straight out of their side before bending, further on
  // longer edges, so ends on the same side still curve round, not hug cards.
  const reach = Math.max(
    40,
    0.35 * Math.hypot(targetX - sourceX, targetY - sourceY)
  )
  const c1x = sourceX + OUTWARD[sourcePosition].x * reach
  const c1y = sourceY + OUTWARD[sourcePosition].y * reach
  const c2x = targetX + OUTWARD[targetPosition].x * reach
  const c2y = targetY + OUTWARD[targetPosition].y * reach
  const path = `M ${sourceX},${sourceY} C ${c1x},${c1y} ${c2x},${c2y} ${targetX},${targetY}`
  // The curve's halfway point.
  const labelX = (sourceX + 3 * c1x + 3 * c2x + targetX) / 8
  const labelY = (sourceY + 3 * c1y + 3 * c2y + targetY) / 8
  const linked = use(HoveredEdgeContext)?.id === id
  const text = typeof label === "string" ? label : ""
  const arrowId = `${id}-arrow`
  const arrowColor =
    linked || selected ? "var(--am-blue)" : "var(--xy-edge-stroke)"

  return (
    <>
      {/* Each edge draws its own arrow so it can match the edge colour. */}
      <defs>
        <marker
          id={arrowId}
          viewBox="-10 -10 20 20"
          markerWidth={10}
          markerHeight={10}
          orient="auto-start-reverse"
        >
          <polyline
            points="-5,-4 0,0 -5,4 -5,-4"
            strokeLinecap="round"
            strokeLinejoin="round"
            style={{ stroke: arrowColor, fill: arrowColor, strokeWidth: 1 }}
          />
        </marker>
      </defs>
      <BaseEdge
        id={id}
        path={path}
        markerEnd={`url(#${arrowId})`}
        style={style}
        className={cn(linked && "linked")}
      />
      <EdgeGrip
        end="source"
        x={sourceX}
        y={sourceY}
        outward={OUTWARD[sourcePosition]}
        shift={sourceShift}
      />
      <EdgeGrip
        end="target"
        x={targetX}
        y={targetY}
        outward={OUTWARD[targetPosition]}
        shift={targetShift}
      />
      {(text || selected || linked) && (
        <EdgeLabelRenderer>
          <input
            value={text}
            placeholder="Add label"
            aria-label="Edge label"
            spellCheck={false}
            onChange={(event) => updateEdge(id, { label: event.target.value })}
            onKeyDown={(event) => {
              if (event.key !== "Enter" && event.key !== "Escape") return
              // Clicking the label selects the edge; finishing releases it.
              event.currentTarget.blur()
              updateEdge(id, { selected: false })
            }}
            style={{
              transform: `translate(-50%, -50%) translate(${labelX}px, ${labelY}px)`,
            }}
            className={cn(
              "nodrag nopan pointer-events-auto absolute z-1001 field-sizing-content min-w-10 rounded-md border border-transparent bg-background px-1.5 py-0.5 text-center text-sm font-semibold text-am-label transition-[border-color,box-shadow] outline-none placeholder:text-am-secondary-label/60 hover:border-black/10 focus:ring-2 focus:ring-ring/50",
              linked && "border-am-blue ring-4 ring-am-blue/15"
            )}
          />
        </EdgeLabelRenderer>
      )}
    </>
  )
}

export { LabeledEdge }
