import { useState } from "react"

import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from "@workspace/ui/components/popover"

import { GROUP_COLORS } from "./groups"
import type { GroupColor } from "./types"

// A circle in the group's colour. It opens a panel with all the colours.
function GroupColorPicker({
  color,
  onChange,
}: {
  color: GroupColor
  onChange: (color: GroupColor) => void
}) {
  const [open, setOpen] = useState(false)

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger
        aria-label={`Change colour (${color})`}
        className="size-8 shrink-0 rounded-full border-2 border-background ring-1 ring-black/10"
        style={{ backgroundColor: GROUP_COLORS[color] }}
      />
      <PopoverContent
        align="start"
        className="grid w-auto grid-cols-4 rounded-2xl p-3"
      >
        {(Object.keys(GROUP_COLORS) as GroupColor[]).map((option) => (
          <button
            key={option}
            type="button"
            title={option}
            aria-label={option}
            aria-pressed={option === color}
            onClick={() => {
              onChange(option)
              setOpen(false)
            }}
            className="size-7 rounded-full ring-offset-2 hover:ring-2 hover:ring-black/15 aria-pressed:ring-2 aria-pressed:ring-am-label"
            style={{ backgroundColor: GROUP_COLORS[option] }}
          />
        ))}
      </PopoverContent>
    </Popover>
  )
}

export { GroupColorPicker }
