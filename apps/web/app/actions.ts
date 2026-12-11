"use server"

import type { AgentReply } from "./types"

// Sends a message to the agent API (apps/api/src/server.py). A failed call
// comes back as a reply, so the chat says so instead of the page crashing.
export async function askAgent(
  prompt: string,
  sessionId: string | null
): Promise<AgentReply> {
  try {
    const response = await fetch(`${process.env.AGENT_API_URL}/chat`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: prompt, session_id: sessionId }),
    })
    if (!response.ok) throw new Error(`Agent API returned ${response.status}`)
    const data: { session_id: string; reply: string } = await response.json()
    return { sessionId: data.session_id, text: data.reply }
  } catch (error) {
    console.error(error)
    return { sessionId, text: "The agent couldn't answer. Try again." }
  }
}
