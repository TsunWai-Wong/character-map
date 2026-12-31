import { useState } from "react"
import { BookOpen, CircleCheck, CircleX, Icon, Wrench } from "lucide-react"

import { cn } from "@workspace/ui/lib/utils"

import type { Step } from "./types"
import "./step-icon.css"

// The icon of a step in the work log. While the step is active, each kind has
// its own icon and movement (see step-icon.css). Any other kind is a wrench.
function StepIcon({ kind, status }: Pick<Step, "kind" | "status">) {
  // Steps that were already done, such as when the log is opened, stay still.
  const [wasDone] = useState(status === "done")
  if (status === "done")
    return (
      <CircleCheck
        className={cn("size-4 overflow-visible", !wasDone && "step-done")}
      >
        {/* Eight sparks around the circle, hidden at rest. */}
        <circle
          cx={12}
          cy={12}
          r={12}
          pathLength={8}
          strokeDasharray="0 1"
          opacity={0}
        />
      </CircleCheck>
    )
  if (status === "failed") return <CircleX className="size-4" />
  if (kind === "thinking") return <ThinkingIcon />
  if (kind === "board") return <BoardIcon />
  if (kind === "photos") return <PhotosIcon />
  if (kind === "plot" || kind === "document")
    return (
      <BookOpen className="step-plot size-4">
        {/* The page that turns. At rest it traces the book's right half. */}
        <path d="M12 5a5 5 0 0 1 4-2h4a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-4a5 5 0 0 0-4 2z" />
      </BookOpen>
    )
  return <Wrench className="step-tool size-4" />
}

// Three hexagons around the centre, each drawn from its top corner.
function ThinkingIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={2}
      strokeLinejoin="round"
      aria-hidden
      className="step-thinking size-4"
    >
      {["12 1.6", "17.2 10.6", "6.8 10.6"].map((top) => (
        <path key={top} d={`M${top}l3.8 2.2v4.4l-3.8 2.2-3.8-2.2v-4.4z`} />
      ))}
    </svg>
  )
}

// Four squares with a line between each two. All are drawn in one corner, and
// the CSS moves each to its own.
function BoardIcon() {
  return (
    <Icon iconNode={[]} className="step-board size-4">
      {[1, 2, 3, 4].map((square) => (
        <rect key={square} x={2} y={2} width={7} height={7} rx={1.5} />
      ))}
      {["M9 5.5h6", "M18.5 9v6", "M15 18.5H9", "M5.5 15V9"].map((line) => (
        <path key={line} d={line} />
      ))}
    </Icon>
  )
}

// A picture: its frame, two hills and the sun.
function PhotosIcon() {
  return (
    <Icon iconNode={[]} className="step-photos size-4 overflow-visible">
      <rect x={3} y={3} width={18} height={18} rx={2} />
      <path d="m21 15-3.086-3.086a2 2 0 0 0-2.828 0L6 21h13a2 2 0 0 0 2-2z" />
      <path d="m3 17.5 2.2-2.2a2 2 0 0 1 2.8 0l5.5 5.7H5a2 2 0 0 1-2-2z" />
      <circle cx={9} cy={9} r={2} />
    </Icon>
  )
}

export { StepIcon }
