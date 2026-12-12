"use client"

import { useState, useTransition } from "react"
import { flushSync } from "react-dom"
import { HttpAgent, type ResumeEntry } from "@ag-ui/client"
import { useReactFlow } from "@xyflow/react"
import { ChevronLeft, ChevronRight, Sparkles } from "lucide-react"

import { Button } from "@workspace/ui/components/button"
import { cn } from "@workspace/ui/lib/utils"

import { AgentComposer, FADE_IN, FADE_OUT } from "./agent-composer"
import { ChatMessages } from "./chat-messages"
import { applyEdit, placeBelow, readGraph, readSelection } from "./graph-state"
import type {
  CharacterNodeType,
  ChatMessage,
  ContextUsage,
  GraphState,
} from "./types"

// POST /agent in apps/api/src/server.py.
const AGENT_URL = `${process.env.NEXT_PUBLIC_AGENT_API_URL}/agent`
const FAILED = "The agent couldn't answer. Try again."

// The chat panel on the right. Its top bar can minimize it: the panel shrinks
// into its corner, leaving just the toggle, while the message box floats to the
// bottom centre (see agent-composer.tsx). Sending a message opens it again.
function AgentPanel({ suggestedQueries }: { suggestedQueries: string[] }) {
  // One agent per chat. Its thread id is the chat's session on the server.
  const [agent] = useState(() => new HttpAgent({ url: AGENT_URL }))
  const flow = useReactFlow<CharacterNodeType>()
  // The model names the chat during its first run.
  const [title, setTitle] = useState("New chat")
  const [messages, setMessages] = useState<ChatMessage[]>([])
  // What the agent is doing during a run, such as "Reading the plot…".
  const [status, setStatus] = useState<string | null>(null)
  const [draft, setDraft] = useState("")
  const [minimized, setMinimized] = useState(false)
  // How full the model's context was at its latest call, from 0 to 1.
  const [contextUsed, setContextUsed] = useState(0)
  // The characters the agent wants to remove, while it waits for a yes or no.
  const [toRemove, setToRemove] = useState<string[]>([])
  const [isPending, startTransition] = useTransition()

  function add(
    role: ChatMessage["role"],
    text: string,
    id: string = crypto.randomUUID()
  ) {
    setMessages((current) => [...current, { id, role, text }])
  }

  function send(text: string) {
    const prompt = text.trim()
    if (!prompt || isPending) return

    setDraft("")
    setMinimized(false)
    add("user", prompt)
    agent.addMessage({ id: crypto.randomUUID(), role: "user", content: prompt })
    run({ status: "cancelled" })
  }

  function answerRemoval(approved: boolean) {
    run(
      { status: "resolved", payload: approved },
      `${approved ? "Removed" : "Kept"} ${toRemove.join(", ")}`
    )
  }

  // Runs the agent. The client refuses to while a question about removals is
  // open, so every run answers it. `step` goes in the chat once that worked.
  function run(answer: Omit<ResumeEntry, "interruptId">, step?: string) {
    const resume = agent.pendingInterrupts.map(({ id }) => ({
      interruptId: id,
      ...answer,
    }))
    setToRemove([])
    agent.setState(readGraph(flow))
    const nextPosition = placeBelow(flow.getNodes())
    setStatus("Thinking…")
    // Each tool call's step, added once its result arrives.
    const steps = new Map<string, string>()
    startTransition(async () => {
      try {
        await agent.runAgent(
          { context: readSelection(flow), resume },
          {
            onStepStartedEvent: () => setStatus("Thinking…"),
            // The buffer holds the thoughts before this event.
            onReasoningMessageContentEvent: ({
              event,
              reasoningMessageBuffer,
            }) =>
              setStatus(thinkingStatus(reasoningMessageBuffer + event.delta)),
            onToolCallStartEvent: ({ event }) =>
              setStatus(toolStatus(event.toolCallName)),
            onToolCallEndEvent: ({ event, toolCallName, toolCallArgs }) => {
              steps.set(event.toolCallId, stepLabel(toolCallName, toolCallArgs))
            },
            onToolCallResultEvent: ({ event }) =>
              add("step", steps.get(event.toolCallId) ?? ""),
            // The client patches `state`, its own copy, after this. It never
            // has the user's edits during the run; only the board does.
            onStateDeltaEvent: ({ event, state }) => {
              setStatus("Updating the board…")
              // Draw now, so the next change finds the cards this one adds.
              flushSync(() =>
                applyEdit(flow, state as GraphState, event.delta, nextPosition)
              )
            },
            onCustomEvent: ({ event }) => {
              if (event.name === "chat_title") setTitle(event.value as string)
              if (event.name !== "context_usage") return
              const usage = event.value as ContextUsage
              setContextUsed(usage.used / usage.window)
            },
            onTextMessageStartEvent: ({ event }) => {
              setStatus(null)
              add("agent", "", event.messageId)
            },
            onTextMessageContentEvent: ({ event }) =>
              setMessages((current) =>
                appendText(current, event.messageId, event.delta)
              ),
            onRunFinishedEvent: () => {
              if (step) add("step", step)
            },
            onRunErrorEvent: () => add("agent", FAILED),
          }
        )
      } catch {
        // The request or its stream failed. A RUN_ERROR comes as an event.
        add("agent", FAILED)
      }
      setStatus(null)
      // After a failed run, the last question is still open.
      const [question] = agent.pendingInterrupts
      setToRemove(question?.metadata?.names ?? [])
      if (question) setMinimized(false)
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
              {title}
            </h2>
          </header>

          <div
            className={cn(
              "flex min-h-0 flex-1 flex-col",
              minimized ? FADE_OUT : FADE_IN
            )}
          >
            <ChatMessages
              messages={messages}
              status={status}
              toRemove={toRemove}
              onAnswerRemoval={answerRemoval}
            />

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

// The chat with more text at the end of one message.
function appendText(messages: ChatMessage[], id: string, delta: string) {
  return messages.map((message) =>
    message.id === id ? { ...message, text: message.text + delta } : message
  )
}

// The status line while the model thinks. Each thought is a bold heading and a
// few sentences; only the latest heading shows.
function thinkingStatus(thoughts: string) {
  const heading = [...thoughts.matchAll(/\*\*(.+?)\*\*/g)].at(-1)?.[1]
  return heading ? `Thinking… ${heading}` : "Thinking…"
}

// The status line while a server tool runs.
function toolStatus(name: string) {
  return name === "find_plot" ? "Reading the plot…" : `Using ${name}…`
}

// The step left in the chat once the tool has run.
function stepLabel(name: string, args: Record<string, unknown>) {
  return name === "find_plot"
    ? `Read the plot of ${String(args.title)}`
    : `Used ${name}`
}

export { AgentPanel }
