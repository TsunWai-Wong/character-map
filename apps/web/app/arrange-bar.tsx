import { use } from "react"
import { useNodes } from "@xyflow/react"
import { WandSparkles } from "lucide-react"

import { Button } from "@workspace/ui/components/button"

import { GlideContext } from "./glide"
import { GroupsContext } from "./groups"
import { useArrangeBoard } from "./use-arrange-board"

// Sits under the toolbar. Its button arranges the cards as a network.
function ArrangeBar() {
  const isEmpty = useNodes().length === 0
  const { glide } = use(GlideContext)
  const { groups } = use(GroupsContext)
  const arrangeBoard = useArrangeBoard()

  return (
    <div className="absolute top-[210px] left-3 rounded-xl border bg-background p-1 shadow-sm">
      <Button
        variant="ghost"
        size="icon-lg"
        tooltip="Arrange the characters"
        tooltipSide="right"
        disabled={isEmpty}
        onClick={() => {
          if (!glide) arrangeBoard(groups)
        }}
        className="text-am-label"
      >
        <WandSparkles className="size-5" strokeWidth={1.9} />
      </Button>
    </div>
  )
}

export { ArrangeBar }
