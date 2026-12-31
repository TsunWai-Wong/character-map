import type { BoardHistory, GraphState } from "./types"

// Changes to one item this close together are one edit, such as typing a name.
const SAME_EDIT_MS = 1000

// Adds what changed on the board since the last call to the history.
function recordEdit(history: BoardHistory, graph: GraphState) {
  const before = listItems(history.graph)
  const after = listItems(graph)
  history.graph = graph

  const changes = Object.keys({ ...before, ...after })
    .map((id) => ({ id, before: before[id], after: after[id] }))
    .filter(
      (change) => JSON.stringify(change.before) !== JSON.stringify(change.after)
    )
  if (!changes.length) return

  const { by, edits } = history
  const at = Date.now()
  const last = edits.at(-1)
  // A removal stays an edit of its own. Merged into the edit that added the
  // item, it would leave no trace.
  if (
    last?.by === by &&
    at - last.at < SAME_EDIT_MS &&
    [...last.changes, ...changes].every(
      ({ id, after }) => id === changes[0]?.id && after
    )
  ) {
    last.at = at
    last.changes = changes.map((change) => ({
      ...change,
      before: last.changes[0]?.before,
    }))
  } else edits.push({ by, at, changes })
}

function listItems({ characters, relations, groups }: GraphState) {
  return { ...characters, ...relations, ...groups }
}

export { recordEdit }
