export type GraphNode = {
  id: string
  type: "character"
  position: { x: number; y: number }
  data: { name: string; role?: string; image?: string }
}

export type GraphEdge = {
  id: string
  source: string
  target: string
  sourceHandle?: string
  targetHandle?: string
  label?: string
}

export type Graph = {
  title: string
  nodes: GraphNode[]
  edges: GraphEdge[]
}
