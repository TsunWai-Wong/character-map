import { useRef, useState } from "react"
import { ArrowUp } from "lucide-react"

import { Button } from "@workspace/ui/components/button"
import { Textarea } from "@workspace/ui/components/textarea"
import { cn } from "@workspace/ui/lib/utils"

import { SignInButton } from "@/components/chatgpt-login"

import { AttachMenu, isAllowed, REFUSED_TEXT } from "./attach-menu"
import { ContextRing } from "./context-ring"
import { FileChip } from "./file-chip"
import { MessageBar } from "./message-bar"
import type { Attachment } from "./types"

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
// can animate between them. While signed out it is off, and as a pill it holds
// the sign-in button, which the open panel shows itself.
function AgentComposer({
  draft,
  onDraftChange,
  attachments,
  onAttach,
  onRemove,
  onSend,
  busy,
  minimized,
  signedOut,
  usesPlan,
  contextUsed,
}: {
  draft: string
  onDraftChange: (draft: string) => void
  attachments: Attachment[]
  onAttach: (files: File[]) => void
  onRemove: (attachment: Attachment) => void
  onSend: () => void
  busy: boolean
  minimized: boolean
  signedOut: boolean
  // Whether the agent runs on the user's ChatGPT plan.
  usesPlan: boolean
  // How full the model's context window is, from 0 to 1.
  contextUsed: number
}) {
  const [focused, setFocused] = useState(false)
  // What the box was when the add menu opened, or null while it is closed.
  // The box keeps that shape until the menu closes, though the menu takes the
  // focus from the field.
  const [menuOver, setMenuOver] = useState<"pill" | "box" | null>(null)
  // When files were last refused, or 0.
  const [refusedAt, setRefusedAt] = useState(0)
  // The failed uploads whose message was closed.
  const [closedIds, setClosedIds] = useState<string[]>([])
  const failed = attachments.find(
    ({ id, status }) => status === "failed" && !closedIds.includes(id)
  )
  const formRef = useRef<HTMLFormElement>(null)
  const textareaRef = useRef<HTMLTextAreaElement>(null)
  const hasFiles = attachments.length > 0
  const pill =
    minimized &&
    (signedOut ||
      (!draft && !hasFiles && (menuOver ? menuOver === "pill" : !focused)))

  function addFiles(picked: File[]) {
    const allowed = picked.filter(isAllowed)
    if (allowed.length) onAttach(allowed)
    if (allowed.length < picked.length) setRefusedAt(Date.now())
    textareaRef.current?.focus()
  }

  return (
    <>
      <form
        ref={formRef}
        onSubmit={(event) => {
          event.preventDefault()
          onSend()
        }}
        className={cn(
          "absolute overflow-hidden border bg-background transition-[right,bottom,width,height,border-radius,box-shadow] duration-300 ease-out focus-within:ring-3 focus-within:ring-ring/50 motion-reduce:transition-none",
          !pill && (hasFiles ? "h-37" : "h-28"),
          !minimized && "right-7 bottom-7 w-[368px] rounded-2xl shadow-sm",
          pill &&
            "right-[calc(50%-210px)] bottom-3 h-[42px] w-[420px] rounded-[21px] shadow-lg",
          minimized &&
            !pill &&
            "right-[calc(50%-260px)] bottom-3 w-[520px] rounded-2xl shadow-lg"
        )}
      >
        {/* The pill's face; clicking it focuses the field, which grows the box.
          The field itself is what keyboard users reach. */}
        <button
          type="button"
          tabIndex={-1}
          aria-hidden
          disabled={signedOut}
          onClick={() => textareaRef.current?.focus()}
          className={cn(
            "absolute inset-0 flex items-center justify-between pr-2 pl-11 text-sm text-muted-foreground",
            pill ? FADE_IN : FADE_OUT
          )}
        >
          <span>{!signedOut && PLACEHOLDER}</span>
          <span
            className={cn(
              "flex size-7 items-center justify-center rounded-full bg-am-fill",
              signedOut && "opacity-50"
            )}
          >
            <ArrowUp className="size-4" />
          </span>
        </button>
        <div
          className={cn("flex h-full flex-col p-2", pill ? FADE_OUT : FADE_IN)}
        >
          {hasFiles && (
            <div className="mb-2 no-scrollbar flex shrink-0 gap-1.5 overflow-x-auto">
              {attachments.map((attachment) => (
                <FileChip
                  key={attachment.id}
                  file={attachment.file}
                  status={attachment.status}
                  onRemove={() => onRemove(attachment)}
                />
              ))}
            </div>
          )}
          <Textarea
            ref={textareaRef}
            value={draft}
            aria-label="Message"
            placeholder={PLACEHOLDER}
            disabled={signedOut}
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
          <div className="relative flex items-center justify-end gap-2">
            {usesPlan && (
              <span className="pointer-events-none absolute inset-x-0 text-center text-xs text-am-secondary-label">
                Using ChatGPT plan
              </span>
            )}
            <ContextRing used={contextUsed} />
            <Button
              type="submit"
              size="icon"
              aria-label="Send"
              // A failed file must be removed first.
              disabled={
                !draft.trim() ||
                busy ||
                signedOut ||
                attachments.some(({ status }) => status === "failed")
              }
              className="rounded-full"
            >
              <ArrowUp />
            </Button>
          </div>
        </div>
        {/* In line with the send button, in the pill and in the full box. */}
        <AttachMenu
          open={menuOver !== null}
          onOpenChange={(open) =>
            setMenuOver(open ? (pill ? "pill" : "box") : null)
          }
          onPick={addFiles}
          disabled={signedOut}
          anchor={formRef}
          className={cn(
            "absolute rounded-full duration-300 ease-out motion-reduce:transition-none",
            pill ? "bottom-1 left-1" : "bottom-2 left-2"
          )}
        />
        {signedOut && (
          <div
            inert={!pill}
            className={cn(
              "absolute inset-0 flex items-center justify-center",
              pill ? FADE_IN : FADE_OUT
            )}
          >
            <SignInButton className="h-8 w-[216px] rounded-full text-sm" />
          </div>
        )}
      </form>
      {refusedAt > 0 ? (
        <MessageBar
          // A new refusal starts its time again.
          key={refusedAt}
          text={REFUSED_TEXT}
          onClose={() => setRefusedAt(0)}
        />
      ) : (
        failed && (
          <MessageBar
            key={failed.id}
            text={failed.error ?? ""}
            onClose={() => setClosedIds([...closedIds, failed.id])}
          />
        )
      )}
    </>
  )
}

export { AgentComposer, FADE_IN, FADE_OUT }
