import { use } from "react"
import { useReactFlow, useViewport, type FitViewOptions } from "@xyflow/react"
import { Minus, Plus } from "lucide-react"

import { Button } from "@workspace/ui/components/button"

import { ChatContext } from "./chat-context"

// Keep fitted cards, and the outlines around them, clear of the floating title,
// toolbar, zoom bar and message box.
const FIT_VIEW_OPTIONS: FitViewOptions = {
  padding: { top: "120px", right: "120px", bottom: "112px", left: "120px" },
  maxZoom: 1,
}

// Also clear of the open agent panel.
const FIT_BESIDE_CHAT: FitViewOptions = {
  padding: { top: "120px", right: "464px", bottom: "112px", left: "120px" },
  maxZoom: 1,
}

function ZoomBar() {
  const { zoomIn, zoomOut, fitView } = useReactFlow()
  const { zoom } = useViewport()
  const { minimized } = use(ChatContext)

  return (
    <div className="absolute bottom-3 left-3 flex items-center gap-0.5 rounded-xl border bg-background p-1 shadow-sm">
      <Button
        variant="ghost"
        size="icon"
        tooltip="Zoom out"
        onClick={() => zoomOut({ duration: 200 })}
      >
        <Minus />
      </Button>
      <span className="w-12 text-center text-sm text-am-label tabular-nums">
        {Math.round(zoom * 100)}%
      </span>
      <Button
        variant="ghost"
        size="icon"
        tooltip="Zoom in"
        onClick={() => zoomIn({ duration: 200 })}
      >
        <Plus />
      </Button>
      <div className="mx-1 h-5 w-px bg-border" />
      <Button
        variant="ghost"
        tooltip="Fit to screen"
        onClick={() =>
          fitView({
            ...(minimized ? FIT_VIEW_OPTIONS : FIT_BESIDE_CHAT),
            duration: 300,
          })
        }
      >
        Fit
      </Button>
    </div>
  )
}

export { FIT_BESIDE_CHAT, FIT_VIEW_OPTIONS, ZoomBar }
