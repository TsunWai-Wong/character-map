"use client"

import { useState, useTransition } from "react"
import { ChevronLeft, ChevronRight, Sparkles } from "lucide-react"

import { Button } from "@workspace/ui/components/button"
import { cn } from "@workspace/ui/lib/utils"

import { askAgent } from "./actions"
import { AgentComposer, FADE_IN, FADE_OUT } from "./agent-composer"
import { ChatMessages } from "./chat-messages"
import type { ChatMessage } from "./types"

// The chat panel on the right. Its top bar can minimize it: the panel shrinks
// into its corner, leaving just the toggle, while the message box floats to the
// bottom centre (see agent-composer.tsx). Sending a message opens it again.
function AgentPanel({
  chatTitle,
  contextWindow,
  suggestedQueries,
}: {
  chatTitle: string
  contextWindow: number
  suggestedQueries: string[]
}) {
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [sessionId, setSessionId] = useState<string | null>(null)
  const [draft, setDraft] = useState("")
  const [minimized, setMinimized] = useState(false)
  const [isPending, startTransition] = useTransition()
  // A rough estimate of the conversation so far, at about four characters a
  // token, as a share of the model's context window.
  const contextUsed =
    messages.reduce((sum, message) => sum + message.text.length, 0) /
    4 /
    contextWindow

  function send(text: string) {
    const prompt = text.trim()
    if (!prompt || isPending) return

    setDraft("")
    setMinimized(false)
    setMessages((current) => [
      ...current,
      { id: crypto.randomUUID(), role: "user", text: prompt },
    ])
    startTransition(async () => {
      const reply = await askAgent(prompt, sessionId)
      setSessionId(reply.sessionId)
      setMessages((current) => [
        ...current,
        { id: crypto.randomUUID(), role: "agent", text: reply.text },
      ])
    })
  }

  return (
    <>
      <aside
        className={cn(
          "absolute top-3 right-3 overflow-hidden rounded-2xl border bg-background shadow-sm transition-[width,height] duration-300 ease-out motion-reduce:transition-none",
          minimized ? "size-11" : "h-[calc(100%-1.5rem)] w-[400px]"
        )}
      >
        {/* A fixed size, so nothing reflows while the panel resizes around it. */}
        <div className="flex h-[calc(100svh-1.5rem-2px)] w-[398px] flex-col">
          {/* An invisible bar: the toggle, then the chat's name. Minimized,
              the panel is just big enough to show the toggle. */}
          <header className="flex h-[42px] shrink-0 items-center gap-1 px-[5px]">
            <Button
              variant="ghost"
              size="icon"
              aria-label={minimized ? "Show chat" : "Hide chat"}
              onClick={() => setMinimized(!minimized)}
            >
              {minimized ? <ChevronLeft /> : <ChevronRight />}
            </Button>
            <h2
              className={cn(
                "truncate text-sm font-semibold text-am-label",
                minimized ? FADE_OUT : FADE_IN
              )}
            >
              {chatTitle}
            </h2>
          </header>

          <div
            className={cn(
              "flex min-h-0 flex-1 flex-col",
              minimized ? FADE_OUT : FADE_IN
            )}
          >
            <ChatMessages messages={messages} isPending={isPending} />

            {/* Suggestions only fill the empty state, leaving the chat more room. */}
            <div className="flex flex-col gap-0.5 px-4">
              {messages.length === 0 &&
                suggestedQueries.map((query) => (
                  <Button
                    key={query}
                    variant="ghost"
                    onClick={() => send(query)}
                    className="h-auto justify-start gap-2.5 px-2 py-1.5 text-left whitespace-normal text-am-secondary-label"
                  >
                    <Sparkles strokeWidth={1.9} />
                    {query}
                  </Button>
                ))}
            </div>
            {/* Room for the docked message box, which sits over the panel. */}
            <div className="h-34 shrink-0" />
          </div>
        </div>
      </aside>

      <AgentComposer
        draft={draft}
        onDraftChange={setDraft}
        onSend={() => send(draft)}
        busy={isPending}
        minimized={minimized}
        contextUsed={contextUsed}
      />
    </>
  )
}

export { AgentPanel }
