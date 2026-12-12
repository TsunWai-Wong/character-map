import { useState } from "react"
import { ChevronRight } from "lucide-react"

import { cn } from "@workspace/ui/lib/utils"

import { StepIcon } from "./step-icon"
import type { Step } from "./types"

// What the agent does in one run. Folded, it shows only the latest step. Opened,
// it shows every step, oldest first, with a line between each two. The first
// row is the toggle either way, so it stays under the pointer.
function WorkLog({ steps }: { steps: Step[] }) {
  const [open, setOpen] = useState(false)
  const shown = open ? steps : steps.slice(-1)
  if (steps.length === 0) return null

  return (
    <ol className="text-sm text-am-secondary-label">
      {shown.map((step, index) => {
        const next = shown[index + 1]
        const label = (
          <span className={cn(step.status === "active" && "shimmer")}>
            {describe(step)}
          </span>
        )
        return (
          // Keyed by row, so the toggle keeps the focus when its step changes.
          <li
            key={index}
            className="flex animate-in gap-3 fade-in motion-reduce:animate-none"
          >
            <span className="flex w-7 shrink-0 flex-col items-center">
              <span className="flex h-5 items-center">
                <StepIcon kind={step.kind} status={step.status} />
              </span>
              {/* Thinking is not linked: it goes away once it is over. */}
              {next && next.kind !== "thinking" && (
                <span className="my-1 w-px flex-1 bg-am-secondary-label/40" />
              )}
            </span>
            <div className={cn("min-w-0", next && "pb-5")}>
              {index === 0 && steps.length > 1 ? (
                <button
                  type="button"
                  aria-expanded={open}
                  onClick={() => setOpen(!open)}
                  className="flex items-start gap-1 rounded-sm text-left transition-colors hover:text-am-label"
                >
                  {label}
                  <ChevronRight
                    className={cn(
                      "my-0.5 size-4 shrink-0 transition-transform motion-reduce:transition-none",
                      open && "rotate-90"
                    )}
                  />
                </button>
              ) : (
                label
              )}
            </div>
          </li>
        )
      })}
    </ol>
  )
}

function describe({ status, doing, done }: Step) {
  if (status === "done") return done
  return status === "failed" ? `${doing} failed` : `${doing}…`
}

export { WorkLog }
