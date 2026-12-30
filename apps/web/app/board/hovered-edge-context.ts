import { createContext } from "react"
import type { Edge } from "@xyflow/react"

// The edge under the pointer. The edge, its label and its two cards highlight
// together. Kept out of the nodes and edges so hover state is never saved.
export const HoveredEdgeContext = createContext<Edge | null>(null)
