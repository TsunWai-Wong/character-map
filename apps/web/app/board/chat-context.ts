import { createContext } from "react"

// Whether the chat is just the message box at the bottom, or the open panel.
const ChatContext = createContext<{
  minimized: boolean
  setMinimized: (minimized: boolean) => void
}>({ minimized: true, setMinimized: () => {} })

export { ChatContext }
