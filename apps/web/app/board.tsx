"use client"

import { useEffect, useState, type RefObject } from "react"
import {
  addEdge,
  ConnectionMode,
  ReactFlow,
  reconnectEdge,
  useConnection,
  useEdgesState,
  useNodesState,
  useReactFlow,
  type Edge,
  type NodeMouseHandler,
} from "@xyflow/react"
import "@xyflow/react/dist/style.css"

import { cn } from "@workspace/ui/lib/utils"

import { ArrangeBar } from "./arrange-bar"
import "./board.css"
import { recordEdit } from "./board-history"
import { CharacterNode } from "./character-node"
import { DotGrid } from "./dot-grid"
import { isTaken, readGraph } from "./graph-state"
import { HoveredEdgeContext } from "./hovered-edge-context"
import { GRIP_RADIUS } from "./edge-grip"
import { chooseSides } from "./edge-sides"
import { LabeledEdge } from "./labeled-edge"
import { Toolbar } from "./toolbar"
import type { BoardHistory, CharacterNodeType, Tool } from "./types"
import { ZoomBar } from "./zoom-bar"

const NODE_TYPES = { character: CharacterNode }
const EDGE_TYPES = { labeled: LabeledEdge }

function Board({ historyRef }: { historyRef: RefObject<BoardHistory> }) {
  const [nodes, setNodes, onNodesChange] = useNodesState<CharacterNodeType>([])
  const [edges, setEdges, onEdgesChange] = useEdgesState<Edge>([])
  const [tool, setTool] = useState<Tool | null>(null)
  const [edgeSource, setEdgeSource] = useState<string | null>(null)
  const [hoveredEdge, setHoveredEdge] = useState<Edge | null>(null)
  const { screenToFlowPosition } = useReactFlow()
  const connecting = useConnection((connection) => connection.inProgress)

  // Every edit, by the user or the agent, ends up in these two lists.
  useEffect(
    () => recordEdit(historyRef.current, readGraph(nodes, edges)),
    [historyRef, nodes, edges]
  )

  function resetTool() {
    setTool(null)
    setEdgeSource(null)
  }

  function handlePaneClick(event: React.MouseEvent) {
    if (tool === "node") {
      const position = screenToFlowPosition({
        x: event.clientX,
        y: event.clientY,
      })
      setNodes((current) => [
        ...current,
        {
          id: crypto.randomUUID(),
          type: "character",
          position,
          data: { name: "" },
        },
      ])
    }
    resetTool()
  }

  // Edge tool: click the source node, then the target node.
  const handleNodeClick: NodeMouseHandler<CharacterNodeType> = (_, node) => {
    if (tool !== "edge") return
    if (!edgeSource) return setEdgeSource(node.id)
    if (edgeSource === node.id) return

    const id = crypto.randomUUID()
    const edge = { id, source: edgeSource, target: node.id }
    setEdges((current) =>
      isTaken(edge, current)
        ? current
        : addEdge(chooseSides(edge, current, nodes), current)
    )
    resetTool()
  }

  return (
    <HoveredEdgeContext value={hoveredEdge}>
      <ReactFlow
        className={cn(
          tool === "node" && "adding-node",
          connecting && "connecting"
        )}
        nodes={nodes}
        edges={edges}
        nodeTypes={NODE_TYPES}
        edgeTypes={EDGE_TYPES}
        onNodesChange={onNodesChange}
        onEdgesChange={onEdgesChange}
        onPaneClick={handlePaneClick}
        onNodeClick={handleNodeClick}
        onEdgeMouseEnter={(_, edge) => setHoveredEdge(edge)}
        onEdgeMouseLeave={() => setHoveredEdge(null)}
        onConnect={(connection) =>
          setEdges((current) =>
            isTaken(connection, current)
              ? current
              : addEdge(connection, current)
          )
        }
        // Drag either end of an edge onto any side of a card to move it.
        onReconnect={(oldEdge, connection) =>
          setEdges((current) =>
            isTaken({ ...connection, id: oldEdge.id }, current)
              ? current
              : reconnectEdge(oldEdge, connection, current, {
                  shouldReplaceId: false,
                })
          )
        }
        // The edge is hidden while its end is dragged, so it never gets a
        // mouse leave; clear its hover highlight here instead.
        onReconnectEnd={() => setHoveredEdge(null)}
        reconnectRadius={GRIP_RADIUS}
        isValidConnection={(connection) =>
          connection.source !== connection.target
        }
        connectionMode={ConnectionMode.Loose}
        nodeOrigin={[0.5, 0.5]}
        defaultEdgeOptions={{ type: "labeled" }}
        panOnScroll
        minZoom={0.1}
        maxZoom={4}
      >
        <DotGrid />
      </ReactFlow>
      <Toolbar
        tool={tool}
        onSelect={(next) => {
          setTool(tool === next ? null : next)
          setEdgeSource(null)
        }}
      />
      <ArrangeBar />
      <ZoomBar />
    </HoveredEdgeContext>
  )
}

export { Board }
