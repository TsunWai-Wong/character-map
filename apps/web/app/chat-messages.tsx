import { useLayoutEffect, useRef } from "react"
import { Check, Sparkles } from "lucide-react"

import { ApprovalBox } from "./approval-box"
import type { ChatMessage } from "./types"

// The conversation. It follows the newest text unless the user scrolled up.
// During a run, a status line under it says what the agent is doing. After one,
// a box below may ask about the characters the agent wants to remove.
function ChatMessages({
  messages,
  status,
  toRemove,
  onAnswerRemoval,
}: {
  messages: ChatMessage[]
  status: string | null
  toRemove: string[]
  onAnswerRemoval: (approved: boolean) => void
}) {
  const endRef = useRef<HTMLDivElement>(null)
  const atBottomRef = useRef(true)

  // A layout effect scrolls before onScroll can see the list taller.
  useLayoutEffect(() => {
    // Sending a message always returns to the bottom.
    if (atBottomRef.current || messages.at(-1)?.role === "user")
      endRef.current?.scrollIntoView()
  }, [messages, status, toRemove])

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
              <p
                key={message.id}
                className="max-w-[85%] self-end rounded-2xl border px-4 py-2.5 text-sm whitespace-pre-wrap text-am-label"
              >
                {message.text}
              </p>
            )
          if (message.role === "step")
            return (
              <p
                key={message.id}
                className="flex items-center gap-1.5 pl-10 text-xs text-am-secondary-label"
              >
                <Check className="size-3.5 shrink-0" strokeWidth={2.2} />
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
        {status && (
          <p className="pl-10 text-sm text-am-secondary-label">{status}</p>
        )}
        <div ref={endRef} />
      </div>
      {toRemove.length > 0 && (
        <ApprovalBox names={toRemove} onAnswer={onAnswerRemoval} />
      )}
    </>
  )
}

export { ChatMessages }
