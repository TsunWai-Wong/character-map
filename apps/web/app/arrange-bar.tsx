import { useNodes, useReactFlow } from "@xyflow/react"
import { Waypoints } from "lucide-react"

import { Button } from "@workspace/ui/components/button"

import { arrange } from "./arrange"
import type { CharacterNodeType } from "./types"
import { FIT_VIEW_OPTIONS } from "./zoom-bar"

// Sits under the toolbar. Its button arranges the cards as a network.
function ArrangeBar() {
  const { getNodes, getEdges, setNodes, setEdges, fitView } =
    useReactFlow<CharacterNodeType>()
  const isEmpty = useNodes().length === 0

  function handleClick() {
    const { nodes, edges } = arrange(getNodes(), getEdges())
    setNodes(nodes)
    setEdges(edges)
    fitView({ ...FIT_VIEW_OPTIONS, duration: 300 })
  }

  return (
    <div className="absolute top-[170px] left-3 rounded-xl border bg-background p-1 shadow-sm">
      <Button
        variant="ghost"
        size="icon-lg"
        title="Arrange the characters"
        aria-label="Arrange the characters"
        disabled={isEmpty}
        onClick={handleClick}
        className="text-am-label"
      >
        <Waypoints className="size-5" strokeWidth={1.9} />
      </Button>
    </div>
  )
}

export { ArrangeBar }
