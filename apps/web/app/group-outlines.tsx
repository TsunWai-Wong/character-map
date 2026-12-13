import { use } from "react"
import { ViewportPortal } from "@xyflow/react"

import { outlineCards, PADDING } from "./card-outline"
import { CARD } from "./edge-curve"
import { GlideContext } from "./glide"
import { GROUP_COLORS, GroupsContext } from "./groups"
import type { CharacterNodeType, Group, Vector } from "./types"

// Added for a group that shares a card with an earlier one, so their borders
// don't lie on top of each other.
const SHARED_PADDING = 10

type Card = Vector & { id: string }

// Draws a border around the cards of each group, behind the edges, with the
// group's name on it above the highest card.
function GroupOutlines({
  nodes,
  onOpen,
}: {
  nodes: CharacterNodeType[]
  onOpen: (group: Group) => void
}) {
  const { groups, draft, activeId, setHoveredId } = use(GroupsContext)
  const { glide } = use(GlideContext)

  // Where each card is drawn now, by its centre.
  const cards = nodes.map(({ id, position: { x, y } }): Card => {
    const from = glide?.cards.get(id)
    if (!glide || !from) return { id, x, y }
    return {
      id,
      x: x + (from.x + CARD.width / 2 - x) * glide.remaining,
      y: y + (from.y + CARD.height / 2 - y) * glide.remaining,
    }
  })

  const outlines: { group: Group; members: Card[]; padding: number }[] = []
  for (const group of groups) {
    const members = cards.filter(({ id }) => group.members.includes(id))
    if (!members.length) continue
    const paddings = outlines
      .filter((other) => other.members.some((card) => members.includes(card)))
      .map((other) => other.padding + SHARED_PADDING)
    outlines.push({ group, members, padding: Math.max(PADDING, ...paddings) })
  }

  return (
    <ViewportPortal>
      <svg className="pointer-events-none absolute -z-1 overflow-visible">
        {outlines.map(({ group, members, padding }) => (
          <polygon
            key={group.id}
            points={outlineCards(members, padding)
              .map(({ x, y }) => `${x},${y}`)
              .join(" ")}
            fill={GROUP_COLORS[group.color]}
            fillOpacity={group.id === activeId ? 0.12 : 0.07}
            stroke={GROUP_COLORS[group.color]}
            strokeWidth={group.id === activeId ? 4 : 3}
            // The delay keeps groups calm while the pointer only passes by.
            className="transition-[fill-opacity,stroke-width] delay-100 motion-reduce:transition-none"
          />
        ))}
      </svg>
      {/* Groups with the same highest card have their names side by side. */}
      {cards.map((card) => (
        <div
          key={card.id}
          className="absolute z-1001 flex -translate-y-1/2 gap-1.5"
          style={{
            left: card.x - CARD.width / 2,
            top: card.y - CARD.height / 2 - PADDING,
          }}
        >
          {outlines
            .filter(({ members }) => findHighest(members) === card)
            .map(({ group }) => (
              <button
                key={group.id}
                type="button"
                aria-label={`Edit group ${group.name}`}
                // Another group can't be opened over unsaved changes.
                disabled={draft !== null}
                onClick={() => onOpen(group)}
                // Before the board picks the group whose outline is here.
                onMouseMove={(event) => {
                  event.stopPropagation()
                  setHoveredId(group.id)
                }}
                className="nopan pointer-events-auto max-w-72 truncate rounded-full px-3.5 py-0.5 text-xl font-semibold text-white"
                style={{ backgroundColor: GROUP_COLORS[group.color] }}
              >
                {group.name || "Group name"}
              </button>
            ))}
        </div>
      ))}
    </ViewportPortal>
  )
}

function findHighest(cards: Card[]) {
  return cards.reduce((highest, card) => (card.y < highest.y ? card : highest))
}

export { GroupOutlines }
