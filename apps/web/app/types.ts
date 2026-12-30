import type { BoardSummary } from "@/lib/types"

// How the list of boards is sorted.
export type Sort = {
  key: Exclude<keyof BoardSummary, "id">
  descending: boolean
}
