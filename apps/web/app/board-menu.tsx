import { useState } from "react"
import { EllipsisVertical, Trash2 } from "lucide-react"

import { Button } from "@workspace/ui/components/button"
import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from "@workspace/ui/components/popover"
import { cn } from "@workspace/ui/lib/utils"

import { deleteBoard } from "@/lib/saved-boards"
import type { BoardSummary } from "@/lib/types"

// The three dots of a row. A deleted board is gone for good, so it asks first.
function BoardMenu({ board }: { board: BoardSummary }) {
  const [open, setOpen] = useState(false)
  const [isAsking, setIsAsking] = useState(false)

  return (
    <Popover
      // A click beside the menu only closes it, and opens no other board.
      modal
      open={open}
      onOpenChange={(next) => {
        setOpen(next)
        if (next) setIsAsking(false)
      }}
    >
      <PopoverTrigger
        render={<Button variant="ghost" size="icon" />}
        aria-label={`Options for ${board.name}`}
        className="hover:bg-black/[0.055]"
      >
        <EllipsisVertical />
      </PopoverTrigger>
      <PopoverContent
        align="end"
        className={cn(
          "rounded-2xl",
          isAsking ? "w-64 gap-3 p-3" : "w-36 p-1.5"
        )}
      >
        {isAsking ? (
          <>
            <p className="break-words text-am-label">
              Delete “{board.name}”? You can&apos;t get it back.
            </p>
            <div className="flex gap-2">
              <Button
                variant="destructive"
                className="rounded-full px-4"
                onClick={() => deleteBoard(board.id)}
              >
                Delete
              </Button>
              <Button
                autoFocus
                variant="secondary"
                className="rounded-full px-4"
                onClick={() => setOpen(false)}
              >
                Cancel
              </Button>
            </div>
          </>
        ) : (
          <Button
            variant="ghost"
            className="justify-start gap-2.5 rounded-xl text-destructive hover:text-destructive"
            onClick={() => setIsAsking(true)}
          >
            <Trash2 />
            Delete
          </Button>
        )}
      </PopoverContent>
    </Popover>
  )
}

export { BoardMenu }
