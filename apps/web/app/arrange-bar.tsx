import { use } from "react"
import { useNodes, useReactFlow } from "@xyflow/react"
import { WandSparkles } from "lucide-react"

import { Button } from "@workspace/ui/components/button"

import { arrange } from "./arrange"
import { GLIDE_MS, GlideContext, startGlide } from "./glide"
import type { CharacterNodeType } from "./types"
import { FIT_VIEW_OPTIONS } from "./zoom-bar"

// Sits under the toolbar. Its button arranges the cards as a network.
function ArrangeBar() {
  const { getNodes, getEdges, setNodes, setEdges, fitView } =
    useReactFlow<CharacterNodeType>()
  const isEmpty = useNodes().length === 0
  const { glide, setGlide } = use(GlideContext)

  function handleClick() {
    if (glide) return
    const nodes = getNodes()
    const edges = getEdges()
    const arranged = arrange(nodes, edges)
    setNodes(arranged.nodes)
    setEdges(arranged.edges)
    fitView({ ...FIT_VIEW_OPTIONS, duration: GLIDE_MS })
    startGlide(nodes, edges, setGlide)
  }

  return (
    <div className="absolute top-[210px] left-3 rounded-xl border bg-background p-1 shadow-sm">
      <Button
        variant="ghost"
        size="icon-lg"
        tooltip="Arrange the characters"
        tooltipSide="right"
        disabled={isEmpty}
        onClick={handleClick}
        className="text-am-label"
      >
        <WandSparkles className="size-5" strokeWidth={1.9} />
      </Button>
    </div>
  )
}

export { ArrangeBar }
