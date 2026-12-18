import { CircleAlert, FileText, LoaderCircle, X } from "lucide-react"

import { Button } from "@workspace/ui/components/button"

import type { Attachment } from "./types"

// A file's name and size. With `onRemove`, it has a cross. In the message box,
// its icon shows its upload's `status`.
function FileChip({
  file,
  status,
  onRemove,
}: {
  file: File
  status?: Attachment["status"]
  onRemove?: () => void
}) {
  const size =
    file.size < 1_000_000
      ? `${Math.ceil(file.size / 1000)} KB`
      : `${(file.size / 1_000_000).toFixed(1)} MB`

  return (
    <span className="flex h-7 max-w-56 shrink-0 items-center gap-1.5 rounded-lg bg-am-fill px-2 text-xs text-am-label">
      {status === "uploading" ? (
        <LoaderCircle
          className="size-3.5 shrink-0 animate-spin text-am-secondary-label"
          aria-label="Uploading"
        />
      ) : status === "failed" ? (
        <CircleAlert
          className="size-3.5 shrink-0 text-am-red"
          aria-label="Failed"
        />
      ) : (
        <FileText
          className="size-3.5 shrink-0 text-am-secondary-label"
          aria-hidden
        />
      )}
      <span className="truncate">{file.name}</span>
      <span className="shrink-0 text-am-secondary-label">{size}</span>
      {onRemove && (
        <Button
          variant="ghost"
          size="icon-xs"
          aria-label={`Remove ${file.name}`}
          onClick={onRemove}
          className="-mr-1.5"
        >
          <X />
        </Button>
      )}
    </span>
  )
}

export { FileChip }
