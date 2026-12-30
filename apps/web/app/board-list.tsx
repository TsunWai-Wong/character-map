"use client"

import { useState, useSyncExternalStore } from "react"
import { useRouter } from "next/navigation"
import { Plus, Search } from "lucide-react"

import { Button } from "@workspace/ui/components/button"
import { Input } from "@workspace/ui/components/input"

import { createBoard, listBoards } from "@/lib/saved-boards"
import type { BoardSummary } from "@/lib/types"

import { BoardTable } from "./board-table"
import { SortMenu } from "./sort-menu"
import type { Sort } from "./types"

// As text, because React compares it with the last one to notice a change.
function readBoards() {
  return JSON.stringify(listBoards())
}

// Another tab can change the boards too, and a row's menu can delete one.
function subscribe(onChange: () => void) {
  window.addEventListener("storage", onChange)
  return () => window.removeEventListener("storage", onChange)
}

function compare(a: BoardSummary, b: BoardSummary, { key, descending }: Sort) {
  const order = key === "name" ? a.name.localeCompare(b.name) : a[key] - b[key]
  return descending ? -order : order
}

function BoardList() {
  const router = useRouter()
  // Null until the page runs in the browser, where the boards are.
  const saved = useSyncExternalStore(subscribe, readBoards, () => null)
  const [query, setQuery] = useState("")
  const [sort, setSort] = useState<Sort>({ key: "editedAt", descending: true })

  const boards: BoardSummary[] = saved ? JSON.parse(saved) : []
  const search = query.trim().toLowerCase()
  const shown = boards
    .filter(({ name }) => name.toLowerCase().includes(search))
    .sort((a, b) => compare(a, b, sort))

  return (
    <>
      <div className="mb-6 flex items-center gap-2">
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute top-2.5 left-3 size-4 text-am-secondary-label" />
          <Input
            type="search"
            value={query}
            onValueChange={setQuery}
            placeholder="Search"
            aria-label="Search boards"
            className="h-9 border-none bg-am-fill pl-9"
          />
        </div>
        <SortMenu sort={sort} onChange={setSort} />
      </div>
      {shown.length > 0 && <BoardTable boards={shown} />}
      {saved && shown.length === 0 && (
        <p className="py-16 text-center text-sm text-am-secondary-label">
          {boards.length > 0
            ? "No board has this name."
            : "No boards yet. Create a map to start."}
        </p>
      )}
      <Button
        size="lg"
        onClick={() => router.push(`/board?id=${createBoard()}`)}
        className="fixed right-6 bottom-6 h-11 rounded-full px-5 shadow-lg"
      >
        <Plus />
        Create a map
      </Button>
    </>
  )
}

export { BoardList }
