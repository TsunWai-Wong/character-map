import type { BoardSummary, SavedBoard } from "./types"

// Each board has its own key, which ends with its id.
const KEY_PREFIX = "character-map-board:"
// Where the app kept its only board before there could be several.
const OLD_BOARD_KEY = "character-map-board"
const OLD_TITLE_KEY = "character-map-title"

const UNTITLED = "Untitled map"

function loadBoard(id: string): SavedBoard | null {
  const saved = localStorage.getItem(KEY_PREFIX + id)
  return saved ? JSON.parse(saved) : null
}

// Returns the id of the new board, which is empty unless `content` fills it.
function createBoard(content: Partial<SavedBoard> = {}): string {
  const now = Date.now()
  const board: SavedBoard = {
    id: crypto.randomUUID(),
    name: UNTITLED,
    createdAt: now,
    editedAt: now,
    nodes: [],
    edges: [],
    groups: [],
    ...content,
  }
  localStorage.setItem(KEY_PREFIX + board.id, JSON.stringify(board))
  return board.id
}

// Every board, with the latest edited one first.
function listBoards(): BoardSummary[] {
  moveOldBoard()
  return Object.keys(localStorage)
    .filter((key) => key.startsWith(KEY_PREFIX))
    .map((key) => summarize(JSON.parse(localStorage[key])))
    .sort((a, b) => b.editedAt - a.editedAt)
}

function summarize(board: SavedBoard): BoardSummary {
  const { id, name, createdAt, editedAt, nodes, edges, groups } = board
  const cardIds = new Set(nodes.map((node) => node.id))
  return {
    id,
    name,
    createdAt,
    editedAt,
    characters: nodes.length,
    edges: edges.length,
    // The board doesn't show a group once all its cards are gone.
    groups: groups.filter(({ members }) => members.some((m) => cardIds.has(m)))
      .length,
  }
}

// Deletes the old copy last, so the board is never without one.
function moveOldBoard() {
  const saved = localStorage.getItem(OLD_BOARD_KEY)
  if (!saved) return
  const content: Pick<SavedBoard, "nodes" | "edges" | "groups"> =
    JSON.parse(saved)
  if (content.nodes.length > 0) {
    const name = localStorage.getItem(OLD_TITLE_KEY)?.trim() || "Character map"
    createBoard({ ...content, name })
  }
  localStorage.removeItem(OLD_BOARD_KEY)
  localStorage.removeItem(OLD_TITLE_KEY)
}

// Keeps what is on the board, without what is selected. Returns whether there
// was room for it.
function saveBoard(
  id: string,
  { nodes, edges, groups }: Pick<SavedBoard, "nodes" | "edges" | "groups">
): boolean {
  return updateBoard(id, {
    nodes: nodes.map(({ id, type, position, data }) => ({
      id,
      type,
      position,
      data,
    })),
    edges: edges.map((edge) => ({ ...edge, selected: undefined })),
    groups,
  })
}

function renameBoard(id: string, name: string) {
  updateBoard(id, { name: name.trim() || UNTITLED })
}

function deleteBoard(id: string) {
  localStorage.removeItem(KEY_PREFIX + id)
  // The browser tells only the other tabs.
  window.dispatchEvent(new Event("storage"))
}

function updateBoard(id: string, change: Partial<SavedBoard>): boolean {
  const board = loadBoard(id)
  const next = JSON.stringify({ ...board, ...change })
  // Opening a board or selecting a card is not an edit.
  if (!board || next === JSON.stringify(board)) return true
  try {
    localStorage.setItem(
      KEY_PREFIX + id,
      JSON.stringify({ ...JSON.parse(next), editedAt: Date.now() })
    )
    return true
  } catch {
    return false
  }
}

export {
  createBoard,
  deleteBoard,
  listBoards,
  loadBoard,
  renameBoard,
  saveBoard,
  UNTITLED,
}
