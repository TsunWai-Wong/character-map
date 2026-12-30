import {
  createContext,
  useState,
  type Dispatch,
  type ReactNode,
  type SetStateAction,
} from "react"

import type { CharacterNodeType, Group, GroupColor } from "./types"

// White text is easy to read on each of these.
const GROUP_COLORS: Record<GroupColor, string> = {
  blue: "#2563eb",
  green: "#166534",
  purple: "#7e22ce",
  gold: "#a16207",
  pink: "#db2777",
  teal: "#0e7490",
  red: "#b91c1c",
  brown: "#5b2c0d",
}

// The groups as the board shows them, and as saved. They differ in the draft:
// the group that is open in the box. The active group, by id, lights up: the
// draft, or else the one under the pointer.
const GroupsContext = createContext<{
  groups: Group[]
  saved: Group[]
  setSaved: Dispatch<SetStateAction<Group[]>>
  draft: Group | null
  setDraft: (draft: Group | null) => void
  activeId?: string
  setHoveredId: (id?: string) => void
}>({
  groups: [],
  saved: [],
  setSaved: () => {},
  draft: null,
  setDraft: () => {},
  setHoveredId: () => {},
})

function GroupsProvider({
  initialGroups,
  children,
}: {
  initialGroups: Group[]
  children: ReactNode
}) {
  const [saved, setSaved] = useState(initialGroups)
  const [draft, setDraft] = useState<Group | null>(null)
  const [hoveredId, setHoveredId] = useState<string>()
  const activeId = draft?.id ?? hoveredId
  const isNew = draft !== null && !saved.some(({ id }) => id === draft.id)
  const groups = isNew
    ? [...saved, draft]
    : saved.map((group) => (group.id === draft?.id ? draft : group))

  return (
    <GroupsContext
      value={{
        groups,
        saved,
        setSaved,
        draft,
        setDraft,
        activeId,
        setHoveredId,
      }}
    >
      {children}
    </GroupsContext>
  )
}

// An unnamed group of the selected cards, in the first colour that is free.
function newGroup(groups: Group[], nodes: CharacterNodeType[]): Group {
  const colors = Object.keys(GROUP_COLORS) as GroupColor[]
  const isFree = (color: GroupColor) =>
    groups.every((group) => group.color !== color)
  return {
    id: crypto.randomUUID(),
    name: "",
    color: colors.find(isFree) ?? "blue",
    members: nodes.filter((node) => node.selected).map((node) => node.id),
  }
}

// Adds a character to the group, or takes it out.
function toggleMember(group: Group, id: string): Group {
  const others = group.members.filter((member) => member !== id)
  const isMember = others.length < group.members.length
  return { ...group, members: isMember ? others : [...others, id] }
}

export { GROUP_COLORS, GroupsContext, GroupsProvider, newGroup, toggleMember }
