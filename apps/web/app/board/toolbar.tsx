import { Spline, UserRound, UsersRoundCollaboration } from "lucide-react"

import { Button } from "@workspace/ui/components/button"

import type { Tool } from "./types"

const TOOLS = [
  {
    id: "node",
    label: "Add character",
    icon: UserRound,
  },
  {
    id: "edge",
    label: "Add edge",
    icon: Spline,
  },
  {
    id: "group",
    label: "Group characters",
    icon: UsersRoundCollaboration,
  },
] as const

function Toolbar({
  tool,
  onSelect,
}: {
  tool: Tool | null
  onSelect: (tool: Tool) => void
}) {
  return (
    <div className="absolute top-[72px] left-3 flex flex-col gap-1 rounded-xl border bg-background p-1 shadow-sm">
      {TOOLS.map(({ id, label, icon: Icon }) => (
        <Button
          key={id}
          variant="ghost"
          size="icon-lg"
          tooltip={label}
          tooltipSide="right"
          aria-pressed={tool === id}
          onClick={() => onSelect(id)}
          className="text-am-label aria-pressed:bg-black/[0.055] aria-pressed:text-am-red"
        >
          <Icon className="size-5" strokeWidth={1.9} />
        </Button>
      ))}
    </div>
  )
}

export { Toolbar }
