import { Trash2 } from "lucide-react"

import { Button } from "@workspace/ui/components/button"

import type { Removal } from "./types"

// What happens to the rest of the board.
const NOTES = {
  character: "Relations of a character go too.",
  group: "Characters of a group stay on the board.",
}

// Asks the user before the agent removes characters or groups from the board.
function ApprovalBox({
  removals,
  onAnswer,
}: {
  removals: Removal[]
  onAnswer: (approved: boolean) => void
}) {
  const kinds = [...new Set(removals.map(({ kind }) => kind))]
  const noun = kinds.length === 1 ? kinds[0] : "item"
  const title =
    removals.length === 1
      ? `Remove this ${noun}?`
      : `Remove these ${removals.length} ${noun}s?`

  return (
    <div
      role="group"
      aria-label={title}
      className="mx-4 flex animate-in flex-col gap-3 rounded-2xl border bg-background p-3 shadow-sm animation-duration-300 fade-in motion-reduce:animate-none"
    >
      <div className="flex items-center gap-3">
        <span className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-destructive/10 text-destructive">
          <Trash2 className="size-4" strokeWidth={1.9} />
        </span>
        <div>
          <p className="text-sm font-semibold text-am-label">{title}</p>
          <p className="text-xs text-am-secondary-label">
            {kinds.map((kind) => NOTES[kind]).join(" ")}
          </p>
        </div>
      </div>
      <div className="flex max-h-24 flex-wrap gap-1.5 overflow-y-auto rounded-xl bg-am-fill p-2.5">
        {removals.map(({ name }, index) => (
          <code
            key={index}
            className="rounded-md bg-destructive/10 px-1.5 py-0.5 font-mono text-xs text-destructive"
          >
            {name}
          </code>
        ))}
      </div>
      <div className="flex gap-2">
        <Button
          variant="destructive"
          className="rounded-full px-4"
          onClick={() => onAnswer(true)}
        >
          Delete
        </Button>
        <Button
          variant="secondary"
          className="rounded-full px-4"
          onClick={() => onAnswer(false)}
        >
          Deny
        </Button>
      </div>
    </div>
  )
}

export { ApprovalBox }
