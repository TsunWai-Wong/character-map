import Link from "next/link"
import { useRouter } from "next/navigation"

import { cn } from "@workspace/ui/lib/utils"

import type { BoardSummary } from "@/lib/types"

import { BoardMenu } from "./board-menu"

const COLUMNS = ["Name", "Last Edit", "Characters", "Edges", "Groups"]

const NUMBER_CELL = "px-3 text-right tabular-nums"

// A click anywhere on a row opens its board. The link is for the keyboard, and
// for opening a board in a new tab.
function BoardTable({ boards }: { boards: BoardSummary[] }) {
  const router = useRouter()

  return (
    <table className="w-full table-fixed text-left text-sm text-am-label/75">
      <thead className="text-xs">
        <tr className="border-b border-am-label">
          {COLUMNS.map((column, index) => (
            <th
              key={column}
              scope="col"
              className={cn(
                "px-3 pb-2 font-medium",
                index === 1 && "w-52",
                index > 1 && "w-26 text-right"
              )}
            >
              {column}
            </th>
          ))}
          <th scope="col" className="w-14">
            <span className="sr-only">Options</span>
          </th>
        </tr>
      </thead>
      <tbody>
        {boards.map((board) => {
          const href = `/board?id=${board.id}`
          return (
            <tr
              key={board.id}
              onClick={() => router.push(href)}
              className="h-12 cursor-pointer border-b transition-colors last:border-b-0 hover:bg-am-fill"
            >
              <td className="px-3">
                <Link
                  href={href}
                  title={board.name}
                  onClick={(event) => event.stopPropagation()}
                  className="block truncate rounded-md font-medium text-am-label outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
                >
                  {board.name}
                </Link>
              </td>
              <td className="truncate px-3">
                {new Date(board.editedAt).toLocaleString(undefined, {
                  dateStyle: "medium",
                  timeStyle: "short",
                })}
              </td>
              <td className={NUMBER_CELL}>{board.characters}</td>
              <td className={NUMBER_CELL}>{board.edges}</td>
              <td className={NUMBER_CELL}>{board.groups}</td>
              {/* Also gets the clicks in the menu, which must not open the
                  board. */}
              <td
                onClick={(event) => event.stopPropagation()}
                className="cursor-default pr-2 text-right"
              >
                <BoardMenu board={board} />
              </td>
            </tr>
          )
        })}
      </tbody>
    </table>
  )
}

export { BoardTable }
