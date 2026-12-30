import { useRef, type ComponentProps } from "react"
import { Paperclip, Plus } from "lucide-react"

import { Button } from "@workspace/ui/components/button"
import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from "@workspace/ui/components/popover"

// Must match document_types and document_max_bytes in apps/api/config.toml.
const FILE_TYPES = [".txt", ".md", ".epub", ".pdf"]
const MAX_FILE_MB = 20
const REFUSED_TEXT = `You can only add ${FILE_TYPES.join(", ")} files, up to ${MAX_FILE_MB} MB each.`

// Checks the name, because browsers don't know the MIME type of every book.
function isAllowed({ name, size }: File) {
  return (
    FILE_TYPES.some((type) => name.toLowerCase().endsWith(type)) &&
    size <= MAX_FILE_MB * 1_000_000
  )
}

// The plus button of the message box. Its menu opens above `anchor`, as wide.
function AttachMenu({
  open,
  onOpenChange,
  onPick,
  disabled,
  anchor,
  className,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  onPick: (files: File[]) => void
  disabled: boolean
  anchor: ComponentProps<typeof PopoverContent>["anchor"]
  className?: string
}) {
  const inputRef = useRef<HTMLInputElement>(null)

  return (
    <>
      <Popover open={open} onOpenChange={onOpenChange}>
        <PopoverTrigger
          render={<Button variant="ghost" size="icon" />}
          aria-label="Add files"
          disabled={disabled}
          // Keeps the focus in the field. Losing it shrinks the box, which
          // would move this button away before the click lands.
          onMouseDown={(event) => event.preventDefault()}
          className={className}
        >
          <Plus />
        </PopoverTrigger>
        <PopoverContent
          anchor={anchor}
          side="top"
          sideOffset={8}
          className="max-h-80 w-(--anchor-width) gap-0 overflow-y-auto rounded-2xl p-1.5"
        >
          <Button
            variant="ghost"
            onClick={() => {
              onOpenChange(false)
              inputRef.current?.click()
            }}
            className="h-9 justify-start gap-2.5 rounded-xl text-am-label focus-visible:border-transparent focus-visible:bg-muted focus-visible:ring-0"
          >
            <Paperclip className="text-am-secondary-label" />
            Add text files
            <span className="font-normal text-am-secondary-label">
              Upload from computer
            </span>
          </Button>
        </PopoverContent>
      </Popover>
      <input
        ref={inputRef}
        type="file"
        multiple
        hidden
        accept={FILE_TYPES.join()}
        onChange={({ currentTarget: input }) => {
          onPick([...(input.files ?? [])])
          // Picking the same file again counts as a change.
          input.value = ""
        }}
      />
    </>
  )
}

export { AttachMenu, isAllowed, REFUSED_TEXT }
