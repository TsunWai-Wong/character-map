import { useLayoutEffect, useRef } from "react"
import { CircleAlert, Sparkles } from "lucide-react"

import { ApprovalBox } from "./approval-box"
import { FileChip } from "./file-chip"
import type { ChatMessage, Removal } from "./types"
import { WorkLog } from "./work-log"

// The conversation. It follows the newest text unless the user scrolled up.
// After a run, a box below may ask about what the agent wants to remove.
function ChatMessages({
  messages,
  toRemove,
  onAnswerRemoval,
}: {
  messages: ChatMessage[]
  toRemove: Removal[]
  onAnswerRemoval: (approved: boolean) => void
}) {
  const endRef = useRef<HTMLDivElement>(null)
  const atBottomRef = useRef(true)

  // Sending a message always returns to the bottom.
  const sentCount = messages.filter(({ role }) => role === "user").length
  useLayoutEffect(() => {
    atBottomRef.current = true
  }, [sentCount])

  // A layout effect scrolls before onScroll can see the list taller.
  useLayoutEffect(() => {
    if (atBottomRef.current) endRef.current?.scrollIntoView()
  }, [messages, toRemove])

  return (
    <>
      <div
        onScroll={({ currentTarget: list }) => {
          const below = list.scrollHeight - list.scrollTop - list.clientHeight
          // Close enough counts, within about a line of text.
          atBottomRef.current = below < 24
        }}
        className="flex flex-1 flex-col gap-5 overflow-y-auto px-5 pt-2 pb-5"
      >
        {messages.map((message) => {
          if (message.role === "user")
            return (
              <div
                key={message.id}
                className="flex max-w-[85%] flex-col items-end gap-1.5 self-end"
              >
                {message.files.map((file, index) => (
                  <FileChip key={index} file={file} />
                ))}
                <p className="rounded-2xl border px-4 py-2.5 text-sm whitespace-pre-wrap text-am-label">
                  {message.text}
                </p>
              </div>
            )
          if (message.role === "work")
            return <WorkLog key={message.id} steps={message.steps} />
          if (message.role === "warning")
            return (
              <p
                key={message.id}
                className="flex gap-2 rounded-xl bg-am-fill p-3 text-xs leading-5 text-am-label"
              >
                <CircleAlert
                  className="mt-0.5 size-4 shrink-0 text-am-red"
                  aria-hidden
                />
                {message.text}
              </p>
            )
          return (
            <div key={message.id} className="flex gap-3">
              <span className="flex size-7 shrink-0 items-center justify-center rounded-lg bg-am-fill">
                <Sparkles className="size-4 text-am-label" strokeWidth={1.9} />
              </span>
              <p className="pt-0.5 text-sm leading-6 whitespace-pre-wrap text-am-label">
                {message.text}
              </p>
            </div>
          )
        })}
        <div ref={endRef} />
      </div>
      {toRemove.length > 0 && (
        <ApprovalBox removals={toRemove} onAnswer={onAnswerRemoval} />
      )}
    </>
  )
}

export { ChatMessages }
