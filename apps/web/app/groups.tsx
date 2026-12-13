import { createContext, useState, type ReactNode } from "react"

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

// The groups on the board, and the draft: the one that is open in the box. Its
// changes already show in `groups`, but only setGroups saves them.
const GroupsContext = createContext<{
  groups: Group[]
  setGroups: (groups: Group[]) => void
  draft: Group | null
  setDraft: (draft: Group | null) => void
  isNew: boolean
}>({
  groups: [],
  setGroups: () => {},
  draft: null,
  setDraft: () => {},
  isNew: false,
})

function GroupsProvider({ children }: { children: ReactNode }) {
  const [saved, setGroups] = useState<Group[]>([])
  const [draft, setDraft] = useState<Group | null>(null)
  const isNew = draft !== null && !saved.some(({ id }) => id === draft.id)
  const groups = isNew
    ? [...saved, draft]
    : saved.map((group) => (group.id === draft?.id ? draft : group))

  return (
    <GroupsContext value={{ groups, setGroups, draft, setDraft, isNew }}>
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
