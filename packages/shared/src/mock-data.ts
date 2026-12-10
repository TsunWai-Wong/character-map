import type { Graph } from "./types.js"

export const GRAPH: Graph = {
  title: "Character map",
  nodes: [
    {
      id: "elena",
      type: "character",
      position: { x: 0, y: 0 },
      data: { name: "Dr. Elena Sato", role: "Scientist" },
    },
    {
      id: "mira",
      type: "character",
      position: { x: 0, y: 200 },
      data: { name: "Mira Vance", role: "Hero" },
    },
    {
      id: "theo",
      type: "character",
      position: { x: -320, y: 400 },
      data: { name: "Theo Hart", role: "Knight" },
    },
    {
      id: "rook",
      type: "character",
      position: { x: 320, y: 400 },
      data: { name: "Captain Rook", role: "Pirate" },
    },
    {
      id: "juno",
      type: "character",
      position: { x: -320, y: 600 },
      data: { name: "Juno Hart" },
    },
  ],
  edges: [
    {
      id: "elena-mira",
      source: "elena",
      target: "mira",
      sourceHandle: "bottom",
      targetHandle: "top",
      label: "mentor",
    },
    {
      id: "mira-theo",
      source: "mira",
      target: "theo",
      sourceHandle: "left",
      targetHandle: "top",
      label: "best friend",
    },
    {
      id: "mira-rook",
      source: "mira",
      target: "rook",
      sourceHandle: "right",
      targetHandle: "top",
      label: "rival",
    },
    {
      id: "theo-juno",
      source: "theo",
      target: "juno",
      sourceHandle: "bottom",
      targetHandle: "top",
      label: "siblings",
    },
  ],
}

export const CHAT_TITLE = "New chat"

// Tokens the agent's model can hold in one conversation.
export const CONTEXT_WINDOW_TOKENS = 200_000

export const SUGGESTED_QUERIES: string[] = [
  "Add each character's family",
  "Group the characters by allegiance",
  "Explain the rivalry between Mira and Rook",
]

export const MOCK_AGENT_REPLY =
  "This is a mock reply. The agent backend isn't connected yet, so the graph is unchanged."
