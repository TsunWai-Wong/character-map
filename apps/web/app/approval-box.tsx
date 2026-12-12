import { Trash2 } from "lucide-react"

import { Button } from "@workspace/ui/components/button"

// Asks the user before the agent removes characters from the board.
function ApprovalBox({
  names,
  onAnswer,
}: {
  names: string[]
  onAnswer: (approved: boolean) => void
}) {
  const title =
    names.length === 1
      ? "Remove this character?"
      : `Remove these ${names.length} characters?`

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
            This also removes their relations.
          </p>
        </div>
      </div>
      <div className="flex max-h-24 flex-wrap gap-1.5 overflow-y-auto rounded-xl bg-am-fill p-2.5">
        {names.map((name, index) => (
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
          Approve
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
