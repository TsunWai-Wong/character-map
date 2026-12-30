"use client"

import { use, useEffect, useRef, useState, type RefObject } from "react"
import { flushSync } from "react-dom"
import { HttpAgent, type ResumeEntry } from "@ag-ui/client"
import { useReactFlow } from "@xyflow/react"
import { ChevronLeft, ChevronRight, Sparkles } from "lucide-react"

import { Button } from "@workspace/ui/components/button"
import { cn } from "@workspace/ui/lib/utils"

import {
  fetchLogin,
  PlanBar,
  SignInButton,
  signOut,
  UNCONFIRMED,
} from "@/components/chatgpt-login"
import type { LoginStatus } from "@/components/types"

import { AgentComposer, FADE_IN, FADE_OUT } from "./agent-composer"
import { ChatContext } from "./chat-context"
import { ChatMessages } from "./chat-messages"
import { applyEdit, placeBelow, readSelection } from "./graph-state"
import { GroupsContext } from "./groups"
import type {
  Attachment,
  BoardHistory,
  CharacterNodeType,
  ChatMessage,
  ContextUsage,
  GraphState,
  Removal,
  RequestFailure,
  Step,
} from "./types"
import { useArrangeBoard } from "./use-arrange-board"

// The routes in apps/api/src/server.py.
const AGENT_URL = `${process.env.NEXT_PUBLIC_AGENT_API_URL}/agent`
const DOCUMENTS_URL = `${process.env.NEXT_PUBLIC_AGENT_API_URL}/documents`
const FAILED = "The agent couldn't answer. Try again."
const LOST = "Lost the connection to the agent. Try again."
const EXPIRED =
  "This chat was idle too long, so the agent no longer remembers its earlier messages. The board is unchanged."

// The chat panel on the right. It starts minimized, and its top bar can minimize
// it again: the panel shrinks into its corner, leaving just the toggle, while the
// message box floats to the bottom centre (see agent-composer.tsx). Sending a
// message opens it.
function AgentPanel({
  suggestedQueries,
  historyRef,
}: {
  suggestedQueries: string[]
  historyRef: RefObject<BoardHistory>
}) {
  // One agent per chat. Its thread id and the browser's cookie pick the chat's
  // session on the server.
  const [agent] = useState(
    () =>
      new HttpAgent({
        url: AGENT_URL,
        fetch: (url, init) => fetch(url, { ...init, credentials: "include" }),
      })
  )
  const flow = useReactFlow<CharacterNodeType>()
  const arrangeBoard = useArrangeBoard()
  const { groups, setSaved } = use(GroupsContext)
  const { minimized, setMinimized } = use(ChatContext)
  // The user can change groups or minimize the chat during a run, so its end
  // needs the latest.
  const arrangeRef = useRef<(fromCurrent: boolean) => void>(() => {})
  useEffect(() => {
    arrangeRef.current = (fromCurrent) => arrangeBoard(groups, fromCurrent)
  })
  // The model names the chat during its first run.
  const [title, setTitle] = useState("New chat")
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [draft, setDraft] = useState("")
  const [attachments, setAttachments] = useState<Attachment[]>([])
  // One upload at a time. A new browser's first upload gets its cookie, and the
  // next request sends it, instead of making a second user.
  const uploads = useRef<Promise<unknown>>(Promise.resolve())
  const removedIds = useRef(new Set<string>())
  // How full the model's context was at its latest call, from 0 to 1.
  const [contextUsed, setContextUsed] = useState(0)
  // What the agent wants to remove, while it waits for a yes or no.
  const [toRemove, setToRemove] = useState<Removal[]>([])
  const [isBusy, setIsBusy] = useState(false)
  const [login, setLogin] = useState<LoginStatus>()
  const signedOut = !!login?.required && !login.signed_in

  // Without an answer, the panel stays as it is. The user signs in outside this
  // page, so it asks again when they come back.
  useEffect(() => {
    const checkLogin = () => fetchLogin().then(setLogin, () => {})
    checkLogin()
    window.addEventListener("focus", checkLogin)
    return () => window.removeEventListener("focus", checkLogin)
  }, [])

  // Once the user leaves this board, the agent's edits have nowhere to go.
  useEffect(() => () => agent.abortRun(), [agent])

  // Not a transition, because React would then hold back a move to another
  // board until the run is over.
  async function whileBusy(work: () => Promise<void>) {
    setIsBusy(true)
    try {
      await work()
    } finally {
      setIsBusy(false)
    }
  }

  async function endLogin() {
    try {
      if (!(await signOut())) add("warning", UNCONFIRMED)
      setLogin(await fetchLogin())
    } catch {
      add("warning", "Couldn't sign out. Try again.")
    }
  }

  function add(
    role: "agent" | "warning",
    text: string,
    id: string = crypto.randomUUID()
  ) {
    setMessages((current) => [...current, { id, role, text }])
  }

  function updateAttachment(id: string, change: Partial<Attachment>) {
    setAttachments((current) =>
      current.map((attachment) =>
        attachment.id === id ? { ...attachment, ...change } : attachment
      )
    )
  }

  // Uploads each file as soon as it is attached, so it is ready by the time the
  // message is sent.
  function attach(files: File[]) {
    const added = files.map((file): Attachment => {
      const id = crypto.randomUUID()
      const upload = uploads.current.then(() =>
        uploadFile(file, agent.threadId)
      )
      uploads.current = upload.catch(() => {})
      upload.then(
        () => updateAttachment(id, { status: "ready" }),
        (error: Error) =>
          updateAttachment(id, { status: "failed", error: error.message })
      )
      return { id, file, upload, status: "uploading" }
    })
    setAttachments((current) => [...current, ...added])
  }

  // Deletes the file on the server too, once it is there. If that fails, the
  // server's own cleanup deletes it later.
  function removeAttachment({ id, upload }: Attachment) {
    removedIds.current.add(id)
    setAttachments((current) => current.filter((a) => a.id !== id))
    upload
      .then((documentId) =>
        fetch(`${DOCUMENTS_URL}/${documentId}`, {
          method: "DELETE",
          credentials: "include",
        })
      )
      .catch(() => {})
  }

  function send(text: string) {
    const prompt = text.trim()
    if (!prompt || isBusy || signedOut) return

    whileBusy(async () => {
      // The whole queue, so a new browser's first run never races an upload
      // for its cookie.
      await uploads.current
      // A file can be removed during the wait.
      const sent = attachments.filter(({ id }) => !removedIds.current.has(id))
      let documents: string[]
      try {
        documents = await Promise.all(sent.map(({ upload }) => upload))
      } catch {
        // The failed file's chip says so, and the message stays in the box.
        return
      }
      setDraft("")
      setAttachments([])
      setMinimized(false)
      setMessages((current) => [
        ...current,
        {
          id: crypto.randomUUID(),
          role: "user",
          text: prompt,
          files: sent.map(({ file }) => file),
        },
      ])
      agent.addMessage({
        id: crypto.randomUUID(),
        role: "user",
        content: prompt,
      })
      await run({ status: "cancelled" }, thinkingStep(), documents)
    })
  }

  function answerRemoval(approved: boolean) {
    const names = toRemove.map(({ name }) => name).join(", ")
    run(
      { status: "resolved", payload: approved },
      approved
        ? startStep("board", `Removing ${names}`, `Removed ${names}`)
        : startStep("board", `Keeping ${names}`, `Kept ${names}`)
    )
  }

  // Runs the agent and logs its work in the chat, starting with `firstStep`.
  // The client refuses to while a question about removals is open, so every
  // run answers it. `documents` are the ids of the files sent with it.
  function run(
    answer: Omit<ResumeEntry, "interruptId">,
    firstStep: Step,
    documents: string[] = []
  ) {
    const resume = agent.pendingInterrupts.map(({ id }) => ({
      interruptId: id,
      ...answer,
    }))
    setToRemove([])
    const history = historyRef.current
    agent.setState(history.graph)
    const edits = history.edits
    history.edits = []
    let wereEditsRead = false
    const hadCards = flow.getNodes().length > 0
    let needsArranging = false
    const nextPosition = placeBelow(flow.getNodes())
    const workId = crypto.randomUUID()
    setMessages((current) => [
      ...current,
      { id: workId, role: "work", steps: [firstStep] },
    ])
    const updateSteps = (update: (steps: Step[]) => Step[]) =>
      setMessages((current) =>
        current.map((message) =>
          message.role === "work" && message.id === workId
            ? { ...message, steps: update(message.steps) }
            : message
        )
      )
    const show = (step: Step) => updateSteps((steps) => putStep(steps, step))
    // How the steps still active at the end of the run turned out.
    let outcome: Step["status"] = "failed"
    return whileBusy(async () => {
      try {
        await agent.runAgent(
          {
            context: readSelection(flow),
            resume,
            forwardedProps: { edits, documents },
          },
          {
            onStepStartedEvent: () => {
              wereEditsRead = true
              show(thinkingStep())
            },
            // The buffer holds the thoughts before this event.
            onReasoningMessageContentEvent: ({
              event,
              reasoningMessageBuffer,
            }) => show(thinkingStep(reasoningMessageBuffer + event.delta)),
            onToolCallEndEvent: ({ event, toolCallName, toolCallArgs }) =>
              show(toolStep(event.toolCallId, toolCallName, toolCallArgs)),
            onToolCallResultEvent: ({ event }) =>
              updateSteps((steps) =>
                steps.map((step) =>
                  step.id === event.toolCallId
                    ? { ...step, status: "done" }
                    : step
                )
              ),
            // The client patches `state`, its own copy, after this. It never
            // has the user's edits during the run; only the board does.
            onStateDeltaEvent: ({ event, state }) => {
              show(
                startStep("board", "Updating the board", "Updated the board")
              )
              // Draw now, so the next change finds the cards this one adds.
              history.by = "agent"
              flushSync(() =>
                applyEdit(
                  flow,
                  setSaved,
                  history.graph,
                  state as GraphState,
                  event.delta,
                  nextPosition
                )
              )
              history.by = "user"
              for (const change of event.delta) {
                const field = change.path.split("/")[3]
                // Other fields, such as a name or a role, move nothing.
                needsArranging ||= !field || field === "members"
              }
            },
            onCustomEvent: ({ event }) => {
              if (event.name === "chat_title") setTitle(event.value as string)
              if (event.name === "work_step") show(event.value as Step)
              if (event.name === "chat_expired")
                add(
                  "warning",
                  messages.some((m) => m.role === "user" && m.files.length)
                    ? `${EXPIRED} Attach its files again.`
                    : EXPIRED
                )
              if (event.name !== "context_usage") return
              const usage = event.value as ContextUsage
              setContextUsed(usage.used / usage.window)
            },
            onTextMessageStartEvent: ({ event }) => {
              updateSteps(dropThinking)
              add("agent", "", event.messageId)
            },
            onTextMessageContentEvent: ({ event }) =>
              setMessages((current) =>
                appendText(current, event.messageId, event.delta)
              ),
            onRunFinishedEvent: () => {
              outcome = "done"
            },
            // The server explains a daily limit, models at their usage limit,
            // models that are down, or a reply that broke. Other errors are not
            // for the user.
            onRunErrorEvent: ({ event }) => {
              add(
                "agent",
                event.code === "busy" ||
                  event.code === "rate_limited" ||
                  event.code === "all_models_failed" ||
                  event.code === "reply_broken"
                  ? event.message
                  : FAILED
              )
              // The login may have ended.
              fetchLogin().then(setLogin, () => {})
            },
          }
        )
      } catch (error) {
        // The request or its stream failed. A RUN_ERROR comes as an event.
        add("agent", describeFailure(error as RequestFailure | undefined))
      }
      if (needsArranging) arrangeRef.current(hadCards)
      // The run failed early, or only removed or kept characters, so the model
      // has not seen these. The next message sends them again.
      if (!wereEditsRead) history.edits.unshift(...edits)
      updateSteps((steps) =>
        dropThinking(steps).map((step) =>
          step.status === "active" ? { ...step, status: outcome } : step
        )
      )
      // After a failed run, the last question is still open.
      const [question] = agent.pendingInterrupts
      setToRemove(question?.metadata?.removals ?? [])
      if (question) setMinimized(false)
    })
  }

  return (
    <>
      <aside
        // Clipped, not hidden: a new message would scroll a hidden overflow,
        // and with it the toggle, out of the minimized panel.
        className={cn(
          "absolute top-3 right-3 overflow-clip rounded-2xl border bg-background shadow-sm transition-[width,height] duration-300 ease-out motion-reduce:transition-none",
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
            {(messages.length > 0 || !signedOut) && (
              <ChatMessages
                messages={messages}
                toRemove={toRemove}
                onAnswerRemoval={answerRemoval}
              />
            )}
            {/* In the middle of an empty chat, or under its messages. */}
            {signedOut && (
              <div
                className={cn(
                  "flex flex-col items-center justify-center gap-3 p-5",
                  messages.length === 0 && "flex-1"
                )}
              >
                <SignInButton />
                <p className="text-center text-xs text-am-secondary-label">
                  The agent runs on your ChatGPT plan.
                  <br />
                  You can edit the map without it.
                </p>
              </div>
            )}

            {/* Suggestions only fill the empty state, leaving the chat more room. */}
            <div className="flex flex-col gap-0.5 px-4">
              {messages.length === 0 &&
                suggestedQueries.map((query) => (
                  <Button
                    key={query}
                    variant="ghost"
                    disabled={signedOut}
                    onClick={() => send(query)}
                    className="h-auto justify-start gap-2.5 px-2 py-1.5 text-left whitespace-normal text-am-secondary-label"
                  >
                    <Sparkles strokeWidth={1.9} />
                    {query}
                  </Button>
                ))}
            </div>
            {login?.required && login.signed_in && (
              <PlanBar email={login.email} busy={isBusy} onSignOut={endLogin} />
            )}
            {/* Room for the docked message box, which sits over the panel. */}
            <div
              className={cn("shrink-0", attachments.length ? "h-43" : "h-34")}
            />
          </div>
        </div>
      </aside>

      <AgentComposer
        draft={draft}
        onDraftChange={setDraft}
        attachments={attachments}
        onAttach={attach}
        onRemove={removeAttachment}
        onSend={() => send(draft)}
        busy={isBusy}
        minimized={minimized}
        signedOut={signedOut}
        contextUsed={contextUsed}
      />
    </>
  )
}

// The chat with more text at the end of one message.
function appendText(messages: ChatMessage[], id: string, delta: string) {
  return messages.map((message) =>
    message.role !== "work" && message.id === id
      ? { ...message, text: message.text + delta }
      : message
  )
}

// What to tell the user when a request failed. The server gives a reason for
// its own refusals, such as a chat that already has a run going.
function describeFailure(failure?: RequestFailure) {
  if (typeof failure?.payload?.detail === "string")
    return failure.payload.detail
  return failure?.status ? FAILED : LOST
}

function dropThinking(steps: Step[]) {
  return steps.filter(({ kind }) => kind !== "thinking")
}

// Makes a step the latest one. It replaces one with the same id, and thinking
// goes away once anything follows it.
function putStep(steps: Step[], step: Step) {
  return [...dropThinking(steps).filter(({ id }) => id !== step.id), step]
}

// Without an id of its own, a step is the run's only one of its kind: a run
// changes the board in many small events, all shown as one step.
function startStep(
  kind: Step["kind"],
  doing: string,
  done: string,
  id: string = kind
): Step {
  return { id, kind, status: "active", doing, done }
}

// Each thought is a bold heading and a few sentences; only the latest heading
// shows.
function thinkingStep(thoughts = "") {
  const heading = [...thoughts.matchAll(/\*\*(.+?)\*\*/g)].at(-1)?.[1]
  return startStep(
    "thinking",
    heading ? `Thinking: ${heading}` : "Thinking",
    "Thought"
  )
}

function toolStep(id: string, name: string, args: Record<string, unknown>) {
  if (name === "find_plot") {
    const plot = `the plot of ${String(args.title)}`
    return startStep("plot", `Reading ${plot}`, `Read ${plot}`, id)
  }
  if (name === "read_document") {
    const lines = `${String(args.document)}, lines ${String(args.start_line)} to ${String(args.end_line)}`
    return startStep("plot", `Reading ${lines}`, `Read ${lines}`, id)
  }
  if (name === "search_document") {
    const search = `${String(args.document)} for “${String(args.pattern)}”`
    return startStep("tool", `Searching ${search}`, `Searched ${search}`, id)
  }
  return startStep("tool", `Using ${name}`, `Used ${name}`, id)
}

// Uploads a file to a chat, and returns its document id. It throws with a
// message for the user.
async function uploadFile(file: File, threadId: string) {
  const failed = `Couldn't attach ${file.name}`
  const response = await fetch(
    `${DOCUMENTS_URL}?thread_id=${encodeURIComponent(threadId)}`,
    {
      method: "POST",
      credentials: "include",
      headers: {
        "Content-Type": "application/octet-stream",
        // A header takes Latin-1 only.
        "X-File-Name": encodeURIComponent(file.name),
      },
      body: file,
    }
  ).catch(() => {
    throw new Error(`${failed}. Try again.`)
  })
  const body = await response.json().catch(() => ({}))
  if (!response.ok) throw new Error(`${failed}: ${body.detail ?? "Try again."}`)
  return body.id as string
}

export { AgentPanel }
