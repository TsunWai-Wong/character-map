import { useEffect, useRef } from "react"
import { Check, Sparkles } from "lucide-react"

import type { ChatMessage } from "./types"

// The conversation, kept scrolled to the newest message. During a run, a
// status line under it says what the agent is doing.
function ChatMessages({
  messages,
  status,
}: {
  messages: ChatMessage[]
  status: string | null
}) {
  const endRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" })
  }, [messages, status])

  return (
    <div className="flex flex-1 flex-col gap-5 overflow-y-auto px-5 pt-2 pb-5">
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
  )
}

export { ChatMessages }
