"use client"

import { useMemo, useState } from "react"
import { redirect, useSearchParams } from "next/navigation"

import { listBoards, loadBoard, renameBoard } from "@/lib/saved-boards"

import { BoardsPanel } from "./boards-panel"
import { CharacterMap } from "./character-map"
import { GraphTitle } from "./graph-title"

// The board that the address names, beside the panel that lists all of them.
function BoardEditor({ suggestedQueries }: { suggestedQueries: string[] }) {
  const id = useSearchParams().get("id") ?? ""
  // Keeps its order while the user switches between boards.
  const [boards, setBoards] = useState(listBoards)
  const [isPanelOpen, setIsPanelOpen] = useState(false)
  // Read once, because the open board keeps its own state from then on.
  const initialBoard = useMemo(() => loadBoard(id), [id])
  if (!initialBoard) redirect("/")

  function rename(name: string) {
    renameBoard(id, name)
    setBoards((current) =>
      current.map((board) => (board.id === id ? { ...board, name } : board))
    )
  }

  return (
    <>
      <BoardsPanel
        boards={boards}
        openId={id}
        open={isPanelOpen}
        onClose={() => setIsPanelOpen(false)}
      />
      <div className="relative min-w-0 flex-1">
        <GraphTitle
          title={boards.find((board) => board.id === id)?.name ?? ""}
          onChange={rename}
          isPanelOpen={isPanelOpen}
          onTogglePanel={() => setIsPanelOpen(!isPanelOpen)}
        />
        {/* A new one for each board, so nothing carries over. */}
        <CharacterMap
          key={id}
          initialBoard={initialBoard}
          suggestedQueries={suggestedQueries}
        />
      </div>
    </>
  )
}

export { BoardEditor }
