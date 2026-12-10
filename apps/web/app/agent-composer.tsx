import { useRef, useState } from "react"
import { ArrowUp } from "lucide-react"

import { Button } from "@workspace/ui/components/button"
import { Textarea } from "@workspace/ui/components/textarea"
import { cn } from "@workspace/ui/lib/utils"

import { ContextRing } from "./context-ring"

// Content that changes with the layout fades out at once, then back in once
// the box has nearly finished moving.
const FADE_IN = "opacity-100 transition-opacity delay-150 duration-200"
const FADE_OUT = "pointer-events-none opacity-0 transition-opacity duration-100"

const PLACEHOLDER = "Ask about this graph…"

// The message box. It is docked at the bottom of the open panel. While the
// panel is minimized it floats at the bottom centre as a one-line pill, which
// grows upwards into the full box when clicked and shrinks back when left
// empty. The pill matches the zoom bar's height and bottom gap (zoom-bar.tsx),
// so the two line up. Position and size are explicit in each state, so CSS
// can animate between them.
function AgentComposer({
  draft,
  onDraftChange,
  onSend,
  busy,
  minimized,
  contextUsed,
}: {
  draft: string
  onDraftChange: (draft: string) => void
  onSend: () => void
  busy: boolean
  minimized: boolean
  // How full the model's context window is, from 0 to 1.
  contextUsed: number
}) {
  const [focused, setFocused] = useState(false)
  const textareaRef = useRef<HTMLTextAreaElement>(null)
  const pill = minimized && !focused && !draft

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault()
        onSend()
      }}
      className={cn(
        "absolute overflow-hidden border bg-background transition-[right,bottom,width,height,border-radius,box-shadow] duration-300 ease-out focus-within:ring-3 focus-within:ring-ring/50 motion-reduce:transition-none",
        !minimized && "right-7 bottom-7 h-28 w-[368px] rounded-2xl shadow-sm",
        pill &&
          "right-[calc(50%-210px)] bottom-3 h-[42px] w-[420px] rounded-[21px] shadow-lg",
        minimized &&
          !pill &&
          "right-[calc(50%-260px)] bottom-3 h-28 w-[520px] rounded-2xl shadow-lg"
      )}
    >
      {/* The pill's face; clicking it focuses the field, which grows the box.
          The field itself is what keyboard users reach. */}
      <button
        type="button"
        tabIndex={-1}
        aria-hidden
        onClick={() => textareaRef.current?.focus()}
        className={cn(
          "absolute inset-0 flex items-center justify-between pr-2 pl-4 text-sm text-muted-foreground",
          pill ? FADE_IN : FADE_OUT
        )}
      >
        {PLACEHOLDER}
        <span className="flex size-7 items-center justify-center rounded-full bg-am-fill">
          <ArrowUp className="size-4" />
        </span>
      </button>
      <div
        className={cn("flex h-full flex-col p-2", pill ? FADE_OUT : FADE_IN)}
      >
        <Textarea
          ref={textareaRef}
          value={draft}
          aria-label="Message"
          placeholder={PLACEHOLDER}
          onChange={(event) => onDraftChange(event.target.value)}
          onFocus={() => setFocused(true)}
          onBlur={() => setFocused(false)}
          onKeyDown={(event) => {
            if (event.key === "Escape") return event.currentTarget.blur()
            if (
              event.key !== "Enter" ||
              event.shiftKey ||
              event.nativeEvent.isComposing
            )
              return
            event.preventDefault()
            onSend()
          }}
          className="min-h-0 flex-1 border-none px-2 shadow-none focus-visible:ring-0"
        />
        <div className="flex items-center justify-end gap-2">
          <ContextRing used={contextUsed} />
          <Button
            type="submit"
            size="icon"
            aria-label="Send"
            disabled={!draft.trim() || busy}
            className="rounded-full"
          >
            <ArrowUp />
          </Button>
        </div>
      </div>
    </form>
  )
}

export { AgentComposer, FADE_IN, FADE_OUT }
