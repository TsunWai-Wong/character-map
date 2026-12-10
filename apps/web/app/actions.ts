"use server"

import { MOCK_AGENT_REPLY } from "@workspace/shared/mock-data"

// Mock backend: replies after a short delay until the real agent is connected.
export async function askAgent(prompt: string): Promise<string> {
  await new Promise((resolve) => setTimeout(resolve, 800))
  return `${MOCK_AGENT_REPLY}\n\nYou asked: “${prompt}”`
}
