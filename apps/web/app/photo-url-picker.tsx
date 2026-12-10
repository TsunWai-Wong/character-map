import { useState } from "react"
import { Pencil } from "lucide-react"

import { Button } from "@workspace/ui/components/button"
import { Input } from "@workspace/ui/components/input"
import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from "@workspace/ui/components/popover"

// The edit button is revealed by hovering a parent with `group/photo`.
function PhotoUrlPicker({
  image,
  onChange,
}: {
  image?: string
  onChange: (image?: string) => void
}) {
  const [open, setOpen] = useState(false)
  const [url, setUrl] = useState("")

  return (
    <Popover
      open={open}
      onOpenChange={(next) => {
        setOpen(next)
        setUrl(image ?? "")
      }}
    >
      <PopoverTrigger
        aria-label="Edit photo"
        className="nodrag absolute right-1 bottom-1 flex size-8 items-center justify-center rounded-md bg-background text-am-label opacity-0 shadow-sm transition-opacity group-hover/photo:opacity-100 focus-visible:opacity-100 data-popup-open:opacity-100"
      >
        <Pencil className="size-4" strokeWidth={2} />
      </PopoverTrigger>
      <PopoverContent align="start" className="w-80 rounded-2xl p-3">
        <form
          className="flex flex-col gap-2"
          onSubmit={(event) => {
            event.preventDefault()
            onChange(url.trim() || undefined)
            setOpen(false)
          }}
        >
          <div className="flex gap-2">
            <Input
              type="url"
              value={url}
              onValueChange={setUrl}
              placeholder="Paste image URL…"
              aria-label="Image URL"
              className="h-8 border-none bg-am-fill focus-visible:ring-0"
            />
            <Button type="submit">Save</Button>
          </div>
          <p className="px-1 text-xs text-am-secondary-label">
            Use a direct link to an image, e.g. https://example.com/photo.jpg.
            Leave it empty to use the default avatar.
          </p>
        </form>
      </PopoverContent>
    </Popover>
  )
}

export { PhotoUrlPicker }
