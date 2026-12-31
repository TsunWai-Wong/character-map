import Link from "next/link"
import { Menu } from "lucide-react"

import { Button } from "@workspace/ui/components/button"

import { LogoIcon } from "@/components/logo"
import { UNTITLED } from "@/lib/saved-boards"

// The bar at the top left: the button for the boards panel, the app's icon, which
// goes to the home page, then the title.
function GraphTitle({
  title,
  onChange,
  isPanelOpen,
  onTogglePanel,
}: {
  title: string
  onChange: (title: string) => void
  isPanelOpen: boolean
  onTogglePanel: () => void
}) {
  return (
    <div className="absolute top-3 left-3 z-10 flex h-12 items-center gap-1 rounded-xl border bg-background px-1 shadow-sm">
      <Button
        variant="ghost"
        size="icon-lg"
        aria-label="Boards"
        aria-expanded={isPanelOpen}
        onClick={onTogglePanel}
        className="text-am-label"
      >
        <Menu className="size-5" strokeWidth={1.9} />
      </Button>
      <Link
        href="/"
        aria-label="Home"
        title="Home"
        className="rounded-lg transition-opacity outline-none hover:opacity-80 focus-visible:ring-3 focus-visible:ring-ring/50"
      >
        <LogoIcon className="size-7" />
      </Link>
      <input
        value={title}
        aria-label="Graph title"
        onChange={(event) => onChange(event.target.value)}
        onBlur={() => onChange(title.trim() || UNTITLED)}
        onKeyDown={(event) => {
          if (event.key === "Enter" || event.key === "Escape")
            event.currentTarget.blur()
        }}
        className="h-8 w-72 truncate rounded-md px-2 text-[15px] font-semibold text-am-label outline-none hover:bg-black/[0.045] focus:bg-transparent focus:ring-3 focus:ring-ring/50"
      />
    </div>
  )
}

export { GraphTitle }
