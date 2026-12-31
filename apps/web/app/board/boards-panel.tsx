import Link from "next/link"
import { ChevronLeft, House } from "lucide-react"

import { Button, buttonVariants } from "@workspace/ui/components/button"
import { cn } from "@workspace/ui/lib/utils"

import type { BoardSummary } from "@/lib/types"

const ROW =
  "flex h-9 min-w-0 items-center gap-2 rounded-lg px-2.5 text-sm text-am-label outline-none hover:bg-black/[0.045] focus-visible:ring-3 focus-visible:ring-ring/50"

// The side panel on the left, which lists the boards. Open, it pushes the
// board aside.
function BoardsPanel({
  boards,
  openId,
  open,
  onClose,
}: {
  boards: BoardSummary[]
  // The board that is being edited.
  openId: string
  open: boolean
  onClose: () => void
}) {
  return (
    <aside
      aria-label="Boards"
      inert={!open}
      className={cn(
        "shrink-0 overflow-hidden bg-background transition-[width] duration-300 ease-out motion-reduce:transition-none",
        open ? "w-64 border-r" : "w-0"
      )}
    >
      {/* A fixed width, so nothing reflows while the panel resizes around it. */}
      <div className="flex h-full w-64 flex-col gap-2 p-3">
        <div className="flex items-center justify-between">
          <Link
            href="/"
            aria-label="Home"
            title="Home"
            className={buttonVariants({ variant: "ghost", size: "icon" })}
          >
            <House />
          </Link>
          <Button
            variant="ghost"
            size="icon"
            aria-label="Hide boards"
            onClick={onClose}
          >
            <ChevronLeft />
          </Button>
        </div>
        <h2 className="px-2.5 pt-1 text-xs font-medium text-am-secondary-label">
          All boards
        </h2>
        {/* Padded, so the focus rings are not cut off. */}
        <nav className="-m-1 min-h-0 flex-1 overflow-y-auto p-1">
          <ul className="flex flex-col gap-0.5">
            {boards.map(({ id, name }) => (
              <li key={id}>
                <Link
                  href={`/board?id=${id}`}
                  title={name}
                  aria-current={id === openId ? "page" : undefined}
                  className={cn(
                    ROW,
                    "aria-[current=page]:bg-black/[0.055] aria-[current=page]:font-medium"
                  )}
                >
                  <span className="truncate">{name}</span>
                </Link>
              </li>
            ))}
          </ul>
        </nav>
      </div>
    </aside>
  )
}

export { BoardsPanel }
