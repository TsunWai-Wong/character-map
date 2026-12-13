import { CircleAlert, X } from "lucide-react"

import { Button } from "@workspace/ui/components/button"

// A short message over the board, as a frosted capsule. Its cross closes it,
// and so does the end of its animation in board.css, after a few seconds.
function MessageBar({ text, onClose }: { text: string; onClose: () => void }) {
  return (
    <div
      role="alert"
      onAnimationEnd={onClose}
      className="message-bar absolute top-3 left-1/2 z-10 flex -translate-x-1/2 items-center gap-2 rounded-full border bg-background/80 py-1 pr-1 pl-3 text-sm font-medium whitespace-nowrap text-am-label shadow-md backdrop-blur-md"
    >
      <CircleAlert className="size-4 shrink-0 text-am-red" aria-hidden />
      {text}
      <Button
        variant="ghost"
        size="icon-sm"
        aria-label="Close"
        className="rounded-full"
        onClick={onClose}
      >
        <X />
      </Button>
    </div>
  )
}

export { MessageBar }
