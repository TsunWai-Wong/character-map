import type { SavedBoard } from "./types"

const KEY = "character-map-board"

// The board as it was when the user left, or an empty one.
function loadBoard(): SavedBoard {
  const saved = localStorage.getItem(KEY)
  return saved ? JSON.parse(saved) : { nodes: [], edges: [], groups: [] }
}

// Keeps the board in this browser, without what is selected. Returns whether
// there was room for it.
function saveBoard({ nodes, edges, groups }: SavedBoard): boolean {
  const board: SavedBoard = {
    nodes: nodes.map(({ id, type, position, data }) => ({
      id,
      type,
      position,
      data,
    })),
    edges: edges.map((edge) => ({ ...edge, selected: undefined })),
    groups,
  }
  try {
    localStorage.setItem(KEY, JSON.stringify(board))
    return true
  } catch {
    return false
  }
}

export { loadBoard, saveBoard }
