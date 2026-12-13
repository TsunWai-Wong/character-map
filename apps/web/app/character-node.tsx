import { use, useState } from "react"
import Image from "next/image"
import { Handle, Position, useReactFlow, type NodeProps } from "@xyflow/react"

import { cn } from "@workspace/ui/lib/utils"

import { GlideContext } from "./glide"
import { GROUP_COLORS, GroupsContext } from "./groups"
import { HoveredEdgeContext } from "./hovered-edge-context"
import { PhotoUrlPicker } from "./photo-url-picker"
import { RoleIconPicker } from "./role-icon-picker"
import type { CharacterNodeType } from "./types"

// A name card: photo on the left; role icon and editable name on the right.
function CharacterNode({
  id,
  data,
  selected,
  positionAbsoluteX,
  positionAbsoluteY,
}: NodeProps<CharacterNodeType>) {
  const { updateNodeData } = useReactFlow()
  const [brokenImage, setBrokenImage] = useState<string>()
  const hoveredEdge = use(HoveredEdgeContext)
  const linked = hoveredEdge?.source === id || hoveredEdge?.target === id
  const { glide } = use(GlideContext)
  const from = glide?.cards.get(id)
  const { groups, draft, activeId } = use(GroupsContext)
  const ownGroups = groups.filter((group) => group.members.includes(id))
  // A hovered edge only lights up its own two cards.
  const activeGroup =
    !hoveredEdge && ownGroups.find((group) => group.id === activeId)

  return (
    <div
      style={{
        ["--group" as string]: activeGroup && GROUP_COLORS[activeGroup.color],
        translate:
          glide && from
            ? `${(from.x - positionAbsoluteX) * glide.remaining}px ${(from.y - positionAbsoluteY) * glide.remaining}px`
            : undefined,
      }}
      className={cn(
        "flex h-32 w-72 animate-in gap-3 rounded-xl border border-black/10 bg-background p-2 shadow-sm transition-[border-color,box-shadow] animation-duration-300 fade-in motion-reduce:animate-none",
        // In the group that lights up: the same halo, in its colour.
        activeGroup && "border-(--group) ring-6 ring-(--group)/25 delay-100",
        selected && "ring-2 ring-am-blue delay-0",
        // Linked by the hovered edge: blue border and a soft halo.
        linked && "border-am-blue ring-6 ring-am-blue/15",
        // While a group is open, a click anywhere on the card only picks it.
        draft && "*:pointer-events-none"
      )}
    >
      <div className="group/photo relative size-28 shrink-0 overflow-hidden rounded-lg bg-am-fill">
        {data.image && data.image !== brokenImage ? (
          // Any host is allowed, so the image is served as-is.
          <Image
            src={data.image}
            alt={data.name}
            fill
            unoptimized
            draggable={false}
            className="object-cover"
            onError={() => setBrokenImage(data.image)}
          />
        ) : (
          // Default avatar until the character has a photo.
          <svg
            viewBox="0 0 96 96"
            className="size-full text-black/15"
            aria-hidden
          >
            <circle cx="48" cy="38" r="18" fill="currentColor" />
            <path
              d="M14 96c0-19 15-32 34-32s34 13 34 32z"
              fill="currentColor"
            />
          </svg>
        )}
        <PhotoUrlPicker
          image={data.image}
          onChange={(image) => updateNodeData(id, { image })}
        />
      </div>
      <div className="relative flex min-w-0 flex-1 items-center">
        <div className="group/icon absolute inset-x-0 top-0 flex">
          <RoleIconPicker
            role={data.role}
            onChange={(role) => updateNodeData(id, { role })}
          />
        </div>
        {/* Grows with its text up to two lines; typing past that is ignored. */}
        <textarea
          value={data.name}
          rows={1}
          spellCheck={false}
          placeholder="Name"
          aria-label="Character name"
          onChange={(event) => {
            const field = event.target
            if (field.scrollHeight > field.clientHeight) return
            updateNodeData(id, { name: field.value.replace(/\n/g, " ") })
          }}
          onBlur={() => updateNodeData(id, { name: data.name.trim() })}
          onKeyDown={(event) => {
            if (event.key !== "Enter" && event.key !== "Escape") return
            event.preventDefault()
            event.currentTarget.blur()
          }}
          className="nodrag -mx-1.5 field-sizing-content max-h-13 min-w-0 flex-1 resize-none overflow-hidden rounded-md px-1.5 py-1.5 text-sm leading-5 font-semibold text-am-label outline-none placeholder:text-am-secondary-label hover:bg-black/[0.045] focus:bg-transparent focus:ring-3 focus:ring-ring/50"
        />
        {/* One dot for each group, also where outlines overlap. */}
        <div className="absolute right-1 bottom-1 flex gap-1">
          {ownGroups.map((group) => (
            <span
              key={group.id}
              title={group.name}
              className="size-2.5 rounded-full"
              style={{ backgroundColor: GROUP_COLORS[group.color] }}
            />
          ))}
        </div>
      </div>
      {/* Connection dots, shown on the selected card (see board.css). All are
          sources, so a link always points from the card it was dragged from. */}
      <Handle type="source" position={Position.Top} id="top" />
      <Handle type="source" position={Position.Right} id="right" />
      <Handle type="source" position={Position.Bottom} id="bottom" />
      <Handle type="source" position={Position.Left} id="left" />
    </div>
  )
}

export { CharacterNode }
