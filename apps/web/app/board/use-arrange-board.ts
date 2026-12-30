import { use } from "react"
import { flushSync } from "react-dom"
import { useReactFlow } from "@xyflow/react"

import { arrange } from "./arrange"
import { ChatContext } from "./chat-context"
import { GLIDE_MS, GlideContext, startGlide } from "./glide"
import type { CharacterNodeType, Group } from "./types"
import { FIT_BESIDE_CHAT, FIT_VIEW_OPTIONS } from "./zoom-bar"

// Gives a function that arranges the board, fits it to the screen, and lets the
// cards glide to their new places.
function useArrangeBoard() {
  const { getNodes, getEdges, setNodes, setEdges, fitView } =
    useReactFlow<CharacterNodeType>()
  const { setGlide } = use(GlideContext)
  const { minimized } = use(ChatContext)

  return (groups: Group[], fromCurrent = false) => {
    const nodes = getNodes()
    const edges = getEdges()
    const arranged = arrange(nodes, edges, groups, fromCurrent)
    // Draw now, so fitView finds the new places of cards just added.
    flushSync(() => {
      setNodes(arranged.nodes)
      setEdges(arranged.edges)
    })
    fitView({
      ...(minimized ? FIT_VIEW_OPTIONS : FIT_BESIDE_CHAT),
      duration: GLIDE_MS,
    })
    startGlide(nodes, edges, setGlide)
  }
}

export { useArrangeBoard }
