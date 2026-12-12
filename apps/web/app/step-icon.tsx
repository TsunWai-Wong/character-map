import { BookOpen, CircleCheck, CircleX, Workflow, Wrench } from "lucide-react"

import type { Step } from "./types"
import "./step-icon.css"

// The icon of a step in the work log. While the step is active, each kind has
// its own icon and movement (see step-icon.css).
function StepIcon({ kind, status }: Pick<Step, "kind" | "status">) {
  if (status === "done") return <CircleCheck className="step-done size-4" />
  if (status === "failed") return <CircleX className="size-4" />
  if (kind === "thinking") return <ThinkingIcon />
  if (kind === "board") return <Workflow className="step-board size-4" />
  if (kind === "tool") return <Wrench className="step-tool size-4" />
  return (
    <BookOpen className="step-plot size-4">
      {/* The page that turns. At rest it traces the book's right half. */}
      <path d="M12 5a5 5 0 0 1 4-2h4a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-4a5 5 0 0 0-4 2z" />
    </BookOpen>
  )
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
