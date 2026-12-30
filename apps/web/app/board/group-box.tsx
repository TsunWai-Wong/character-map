import { use } from "react"
import { UsersRoundCollaboration, X } from "lucide-react"

import { Button } from "@workspace/ui/components/button"
import { Input } from "@workspace/ui/components/input"

import { GroupColorPicker } from "./group-color-picker"
import { GROUP_COLORS, GroupsContext, toggleMember } from "./groups"
import type { CharacterNodeType, Group } from "./types"
import { useArrangeBoard } from "./use-arrange-board"

// Makes or edits a group. Its members are picked on the board (see board.tsx).
function GroupBox({
  draft,
  nodes,
  onClose,
}: {
  draft: Group
  nodes: CharacterNodeType[]
  onClose: () => void
}) {
  const { groups, saved, setSaved, setDraft } = use(GroupsContext)
  const arrangeBoard = useArrangeBoard()
  const isNew = !saved.some(({ id }) => id === draft.id)
  const title = isNew ? "Group characters" : "Edit group"
  const color = GROUP_COLORS[draft.color]
  const members = nodes.filter(({ id }) => draft.members.includes(id))

  function save(next: Group[]) {
    setSaved(next)
    onClose()
    const membersIn = (groups: Group[]) =>
      groups.find(({ id }) => id === draft.id)?.members.join()
    // A new name or colour moves nothing.
    if (membersIn(next) !== membersIn(saved)) arrangeBoard(next, true)
  }

  return (
    <form
      aria-label={title}
      onSubmit={(event) => {
        event.preventDefault()
        save(groups)
      }}
      className="absolute top-[72px] left-[70px] flex w-80 animate-in flex-col gap-3 rounded-2xl border bg-background p-3 shadow-sm animation-duration-300 fade-in motion-reduce:animate-none"
    >
      <div className="flex items-center gap-3">
        <span
          className="flex size-9 shrink-0 items-center justify-center rounded-lg"
          // The colour at 10%.
          style={{ color, backgroundColor: `${color}1a` }}
        >
          <UsersRoundCollaboration className="size-5" strokeWidth={1.9} />
        </span>
        <div>
          <p className="text-sm font-semibold text-am-label">{title}</p>
          <p className="text-xs text-am-secondary-label">
            Click cards to add or remove them.
          </p>
        </div>
      </div>
      <div className="flex items-center gap-2">
        <GroupColorPicker
          color={draft.color}
          onChange={(color) => setDraft({ ...draft, color })}
        />
        <Input
          autoFocus
          value={draft.name}
          onValueChange={(name) => setDraft({ ...draft, name })}
          placeholder="Group name"
          aria-label="Group name"
          className="border-none bg-am-fill focus-visible:ring-0"
        />
      </div>
      <div className="flex max-h-24 min-h-11 flex-wrap gap-1.5 overflow-y-auto rounded-xl bg-am-fill p-2.5">
        {members.map(({ id, data }) => (
          <Button
            key={id}
            variant="outline"
            size="xs"
            aria-label={`Remove ${data.name || "unnamed"}`}
            onClick={() => setDraft(toggleMember(draft, id))}
          >
            {data.name || "Unnamed"}
            <X />
          </Button>
        ))}
      </div>
      <div className="flex gap-2">
        <Button
          type="submit"
          disabled={!draft.name.trim() || !members.length}
          className="rounded-full px-4"
        >
          {isNew ? "Create" : "Save"}
        </Button>
        <Button
          variant="secondary"
          className="rounded-full px-4"
          onClick={onClose}
        >
          Cancel
        </Button>
        {!isNew && (
          <Button
            variant="destructive"
            className="ml-auto rounded-full px-4"
            onClick={() => save(groups.filter(({ id }) => id !== draft.id))}
          >
            Delete group
          </Button>
        )}
      </div>
    </form>
  )
}

export { GroupBox }
