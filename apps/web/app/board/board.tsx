"use client"

import { use, useEffect, useRef, useState, type RefObject } from "react"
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
  type ReactFlowProps,
} from "@xyflow/react"
import "@xyflow/react/dist/style.css"

import { cn } from "@workspace/ui/lib/utils"

import { saveBoard } from "@/lib/saved-boards"
import type { SavedBoard } from "@/lib/types"

import { ArrangeBar } from "./arrange-bar"
import "./board.css"
import { recordEdit } from "./board-history"
import { findGroupAt } from "./card-outline"
import { CharacterNode } from "./character-node"
import { DotGrid } from "./dot-grid"
import { isTaken, readGraph } from "./graph-state"
import { GroupBox } from "./group-box"
import { GroupOutlines } from "./group-outlines"
import { GroupsContext, newGroup, toggleMember } from "./groups"
import { HoveredEdgeContext } from "./hovered-edge-context"
import { GRIP_RADIUS } from "./edge-grip"
import { chooseSides } from "./edge-sides"
import { LabeledEdge } from "./labeled-edge"
import { MessageBar } from "./message-bar"
import { Toolbar } from "./toolbar"
import type {
  BoardHistory,
  CharacterNodeType,
  Group,
  Relation,
  Tool,
} from "./types"
import { FIT_VIEW_OPTIONS, ZoomBar } from "./zoom-bar"

// Saves once a drag or some typing pauses, not at each step of it.
const SAVE_DELAY_MS = 200

const SETTINGS = {
  nodeTypes: { character: CharacterNode },
  edgeTypes: { labeled: LabeledEdge },
  defaultEdgeOptions: { type: "labeled" },
  connectionMode: ConnectionMode.Loose,
  isValidConnection: ({ source, target }) => source !== target,
  reconnectRadius: GRIP_RADIUS,
  nodeOrigin: [0.5, 0.5],
  panOnScroll: true,
  minZoom: 0.1,
  maxZoom: 4,
} satisfies ReactFlowProps<CharacterNodeType>

function Board({
  initialBoard,
  historyRef,
}: {
  initialBoard: SavedBoard
  historyRef: RefObject<BoardHistory>
}) {
  const [nodes, setNodes, onNodesChange] = useNodesState(initialBoard.nodes)
  const [edges, setEdges, onEdgesChange] = useEdgesState(initialBoard.edges)
  const [tool, setTool] = useState<Tool | null>(null)
  const [edgeSource, setEdgeSource] = useState<string | null>(null)
  const [hoveredEdge, setHoveredEdge] = useState<Edge | null>(null)
  // When an edge over the limit was last refused, or 0 once that is read.
  const [refusedAt, setRefusedAt] = useState(0)
  const [isTooBig, setIsTooBig] = useState(false)
  const { groups, saved, draft, setDraft, setHoveredId } = use(GroupsContext)
  const { screenToFlowPosition } = useReactFlow()
  const connecting = useConnection((connection) => connection.inProgress)

  // Every edit, by the user or the agent, ends up in these three lists.
  const latest = useRef({ nodes, edges, groups: saved })
  useEffect(() => {
    latest.current = { nodes, edges, groups: saved }
    recordEdit(historyRef.current, readGraph(nodes, edges, saved))
    const timer = setTimeout(
      () => setIsTooBig(!saveBoard(initialBoard.id, latest.current)),
      SAVE_DELAY_MS
    )
    return () => clearTimeout(timer)
  }, [historyRef, initialBoard.id, nodes, edges, saved])

  // Keeps an edit made just before the user leaves this board.
  useEffect(
    () => () => {
      saveBoard(initialBoard.id, latest.current)
    },
    [initialBoard.id]
  )

  // Two characters have at most one edge each way. Says so if this is another.
  function checkLimit(edge: Relation & { id?: string }) {
    const taken = isTaken(edge, edges)
    if (taken) setRefusedAt(Date.now())
    return !taken
  }

  // Adds an edge on the card sides that suit it best, whichever were dragged.
  function connect({ source, target }: Relation) {
    const edge = { id: crypto.randomUUID(), source, target }
    if (checkLimit(edge))
      setEdges((current) => addEdge(chooseSides(edge, current, nodes), current))
  }

  function resetTool() {
    setTool(null)
    setEdgeSource(null)
    setDraft(null)
  }

  // While a group is open, clicks on cards pick its members instead of
  // selecting them.
  function openGroup(group: Group) {
    setTool("group")
    setDraft(group)
    setNodes((current) => current.map((node) => ({ ...node, selected: false })))
  }

  // Where the pointer is on the board.
  function findPoint(event: React.MouseEvent) {
    return screenToFlowPosition({ x: event.clientX, y: event.clientY })
  }

  function handlePaneClick(event: React.MouseEvent) {
    // A click beside a card must not lose the open group.
    if (draft) return
    if (tool === "node") {
      const position = findPoint(event)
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
    if (draft) return setDraft(toggleMember(draft, node.id))
    if (tool !== "edge") return
    if (!edgeSource) return setEdgeSource(node.id)
    if (edgeSource === node.id) return

    connect({ source: edgeSource, target: node.id })
    resetTool()
  }

  return (
    <HoveredEdgeContext
      // An edge deleted while hovered never gets a mouse leave, so look it up.
      value={edges.find((edge) => edge.id === hoveredEdge?.id) ?? null}
    >
      <ReactFlow
        {...SETTINGS}
        className={cn(
          tool === "node" && "adding-node",
          connecting && "connecting"
        )}
        nodes={nodes}
        edges={edges}
        // With no cards yet, it would wait for the first one and zoom to it.
        fitView={initialBoard.nodes.length > 0}
        fitViewOptions={FIT_VIEW_OPTIONS}
        onNodesChange={onNodesChange}
        onEdgesChange={onEdgesChange}
        onPaneClick={handlePaneClick}
        onNodeClick={handleNodeClick}
        onMouseMove={(event) =>
          setHoveredId(findGroupAt(findPoint(event), groups, nodes)?.id)
        }
        onMouseLeave={() => setHoveredId()}
        onEdgeMouseEnter={(_, edge) => setHoveredEdge(edge)}
        onEdgeMouseLeave={() => setHoveredEdge(null)}
        onConnect={connect}
        // Drag either end of an edge onto any side of a card to move it.
        onReconnect={(oldEdge, connection) => {
          if (checkLimit({ ...connection, id: oldEdge.id }))
            setEdges((current) =>
              reconnectEdge(oldEdge, connection, current, {
                shouldReplaceId: false,
              })
            )
        }}
        // The edge is hidden while its end is dragged, so it never gets a
        // mouse leave; clear its hover highlight here instead.
        onReconnectEnd={() => setHoveredEdge(null)}
        elementsSelectable={!draft}
      >
        <DotGrid />
        <GroupOutlines nodes={nodes} onOpen={openGroup} />
      </ReactFlow>
      <Toolbar
        tool={tool}
        onSelect={(next) => {
          resetTool()
          if (next === tool) return
          if (next === "group") openGroup(newGroup(groups, nodes))
          else setTool(next)
        }}
      />
      <ArrangeBar />
      {draft && <GroupBox draft={draft} nodes={nodes} onClose={resetTool} />}
      <ZoomBar />
      {refusedAt > 0 && (
        <MessageBar
          // A new refusal starts its time again.
          key={refusedAt}
          text="Two characters can have only one edge in each direction."
          onClose={() => setRefusedAt(0)}
        />
      )}
      {isTooBig && (
        <MessageBar
          text="This map is too big to save."
          onClose={() => setIsTooBig(false)}
        />
      )}
    </HoveredEdgeContext>
  )
}

export { Board }
