import { ArrowDownUp, Check } from "lucide-react"

import { Button } from "@workspace/ui/components/button"
import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from "@workspace/ui/components/popover"

import type { Sort } from "./types"

const KEYS: { key: Sort["key"]; label: string }[] = [
  { key: "name", label: "Name" },
  { key: "editedAt", label: "Last edit" },
  { key: "createdAt", label: "Date created" },
  { key: "characters", label: "Characters" },
  { key: "edges", label: "Edges" },
  { key: "groups", label: "Groups" },
]

const ORDERS = [
  { descending: false, label: "Ascending" },
  { descending: true, label: "Descending" },
]

function SortMenu({
  sort,
  onChange,
}: {
  sort: Sort
  onChange: (sort: Sort) => void
}) {
  return (
    <Popover>
      <PopoverTrigger
        render={<Button variant="ghost" size="icon-lg" />}
        aria-label="Sort by"
        className="text-am-label"
      >
        <ArrowDownUp />
      </PopoverTrigger>
      <PopoverContent align="end" className="w-52 gap-1 rounded-2xl p-1.5">
        <fieldset>
          <legend className="px-2.5 py-1 text-xs text-am-secondary-label">
            Sort by
          </legend>
          {KEYS.map(({ key, label }) => (
            <Choice
              key={key}
              name="sort-key"
              label={label}
              checked={sort.key === key}
              onPick={() => onChange({ ...sort, key })}
            />
          ))}
        </fieldset>
        <fieldset className="border-t pt-1">
          <legend className="sr-only">Order</legend>
          {ORDERS.map(({ descending, label }) => (
            <Choice
              key={label}
              name="sort-order"
              label={label}
              checked={sort.descending === descending}
              onPick={() => onChange({ ...sort, descending })}
            />
          ))}
        </fieldset>
      </PopoverContent>
    </Popover>
  )
}

function Choice({
  name,
  label,
  checked,
  onPick,
}: {
  name: string
  label: string
  checked: boolean
  onPick: () => void
}) {
  return (
    <label className="relative flex h-8 cursor-pointer items-center justify-between rounded-xl px-2.5 text-am-label hover:bg-muted has-focus-visible:bg-muted">
      <input
        type="radio"
        name={name}
        checked={checked}
        onChange={onPick}
        className="sr-only"
      />
      {label}
      {checked && <Check className="size-4" />}
    </label>
  )
}

export { SortMenu }
