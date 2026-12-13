import { use } from "react"
import {
  BaseEdge,
  EdgeLabelRenderer,
  useEdges,
  useNodes,
  useReactFlow,
  type EdgeProps,
} from "@xyflow/react"

import { cn } from "@workspace/ui/lib/utils"

import { edgeCurve } from "./edge-curve"
import { EdgeGrip } from "./edge-grip"
import { HoveredEdgeContext } from "./hovered-edge-context"

// A curve from one card side to another, with an arrow and an editable label
// on it. Either end can be dragged to another side (see onReconnect in
// board.tsx). An empty label shows while the edge is hovered, as a prompt to
// name it, and while it is selected (clicking the label selects the edge), so
// it stays up while typing. React counts the label as part of the edge for
// hover, as it renders from here. Labels sit above z-index 1000, where React
// Flow lifts a selected card and its edges.
function LabeledEdge(props: EdgeProps) {
  const { id, label, selected, style } = props
  const { updateEdge } = useReactFlow()
  const edge = {
    ...props,
    sourceHandle: props.sourceHandleId,
    targetHandle: props.targetHandleId,
  }
  const curve = edgeCurve(edge, useEdges(), useNodes())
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
        path={curve.path}
        markerEnd={`url(#${arrowId})`}
        style={style}
        className={cn(linked && "linked")}
      />
      <EdgeGrip end="source" {...curve.source} />
      <EdgeGrip end="target" {...curve.target} />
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
              transform: `translate(-50%, -50%) translate(${curve.label.x}px, ${curve.label.y}px)`,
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
