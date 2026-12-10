import { useState } from "react"
import { Search, SmilePlus } from "lucide-react"

import { Button } from "@workspace/ui/components/button"
import { Input } from "@workspace/ui/components/input"
import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from "@workspace/ui/components/popover"
import { cn } from "@workspace/ui/lib/utils"

import { ROLE_ICON_GROUPS, ROLE_ICONS } from "./role-icons"

// The add/change icon is revealed by hovering a parent with `group/icon`.
function RoleIconPicker({
  role,
  onChange,
}: {
  role?: string
  onChange: (role?: string) => void
}) {
  const [open, setOpen] = useState(false)
  const [query, setQuery] = useState("")
  const selected = role ? ROLE_ICONS.get(role) : undefined

  const search = query.trim().toLowerCase()
  const groups = ROLE_ICON_GROUPS.map((group) => ({
    ...group,
    icons: group.icons.filter((role) =>
      role.name.toLowerCase().includes(search)
    ),
  })).filter((group) => group.icons.length > 0)

  function pick(next?: string) {
    onChange(next)
    setOpen(false)
  }

  return (
    <Popover
      open={open}
      onOpenChange={(next) => {
        setOpen(next)
        setQuery("")
      }}
    >
      <PopoverTrigger
        title={role}
        aria-label={selected ? `Change role icon (${role})` : "Add role icon"}
        className={cn(
          "nodrag flex size-8 items-center justify-center rounded-md text-am-secondary-label transition-colors hover:bg-black/[0.07]",
          // Offset the button padding so the icon lines up with the name text.
          selected
            ? "-ml-1.5 text-am-label data-popup-open:bg-black/[0.07]"
            : "bg-am-fill"
        )}
      >
        {selected ? (
          <selected.icon className="size-5" strokeWidth={1.75} />
        ) : (
          <SmilePlus
            className="size-4 opacity-0 transition-opacity group-hover/icon:opacity-100 in-data-popup-open:opacity-100"
            strokeWidth={1.9}
          />
        )}
      </PopoverTrigger>
      <PopoverContent align="start" className="w-80 gap-0 rounded-2xl p-3">
        <div className="relative">
          <Search className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-am-secondary-label" />
          <Input
            value={query}
            onValueChange={setQuery}
            placeholder="Search roles"
            aria-label="Search roles"
            className="h-9 border-none bg-am-fill pl-8 focus-visible:ring-0"
          />
        </div>
        <div className="mt-1 max-h-72 overflow-y-auto">
          {groups.map((group) => (
            <section key={group.label}>
              <h3 className="px-1 pt-3 pb-1 text-xs font-medium text-am-secondary-label">
                {group.label}
              </h3>
              <div className="grid grid-cols-8">
                {group.icons.map(({ name, icon: Icon }) => (
                  <button
                    key={name}
                    type="button"
                    title={name}
                    aria-label={name}
                    aria-pressed={name === role}
                    onClick={() => pick(name)}
                    className="flex size-9 items-center justify-center rounded-lg text-am-label hover:bg-black/[0.055] aria-pressed:bg-black/[0.055]"
                  >
                    <Icon className="size-5" strokeWidth={1.75} />
                  </button>
                ))}
              </div>
            </section>
          ))}
          {groups.length === 0 && (
            <p className="py-8 text-center text-am-secondary-label">
              No roles found
            </p>
          )}
        </div>
        {selected && (
          <div className="-mx-3 mt-2 flex justify-end border-t px-3 pt-3">
            <Button variant="secondary" size="sm" onClick={() => pick()}>
              Remove
            </Button>
          </div>
        )}
      </PopoverContent>
    </Popover>
  )
}

export { RoleIconPicker }
