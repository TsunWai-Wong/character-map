"use client"

import { useState } from "react"

const KEY = "character-map-title"

// The title is kept in this browser, like the board.
function GraphTitle({ initialTitle }: { initialTitle: string }) {
  const [title, setTitle] = useState(
    () => localStorage.getItem(KEY)?.trim() || initialTitle
  )

  return (
    <div className="absolute top-3 left-3 flex h-12 items-center rounded-xl border bg-background px-2 shadow-sm">
      <input
        value={title}
        aria-label="Graph title"
        onChange={(event) => {
          setTitle(event.target.value)
          localStorage.setItem(KEY, event.target.value)
        }}
        onBlur={() => setTitle((current) => current.trim() || initialTitle)}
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
