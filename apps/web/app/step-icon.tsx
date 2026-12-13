import { useState } from "react"
import { BookOpen, CircleCheck, CircleX, Workflow, Wrench } from "lucide-react"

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
  if (kind === "board") return <Workflow className="step-board size-4" />
  if (kind === "plot")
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

export { StepIcon }
