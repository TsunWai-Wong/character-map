import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@workspace/ui/components/tooltip"

// A small ring that fills clockwise from the top with how much of the
// model's context window the conversation uses (`used`, from 0 to 1).
// Hovering it shows the percentage.
function ContextRing({ used }: { used: number }) {
  const percent = Math.min(Math.round(used * 100), 100)
  const radius = 7
  const length = 2 * Math.PI * radius
  const label = `Context window ${percent}% full`

  return (
    <Tooltip>
      <TooltipTrigger render={<span className="flex" />}>
        <svg
          viewBox="0 0 18 18"
          role="img"
          aria-label={label}
          className="size-4.5"
        >
          <circle
            cx={9}
            cy={9}
            r={radius}
            fill="none"
            strokeWidth={2.5}
            className="stroke-black/10"
          />
          {/* Only when something is used: a round cap would show a dot at 0. */}
          {used > 0 && (
            <circle
              cx={9}
              cy={9}
              r={radius}
              fill="none"
              strokeWidth={2.5}
              strokeLinecap="round"
              strokeDasharray={`${Math.min(used, 1) * length} ${length}`}
              transform="rotate(-90 9 9)"
              className="stroke-am-secondary-label transition-[stroke-dasharray] duration-300"
            />
          )}
        </svg>
      </TooltipTrigger>
      <TooltipContent>{percent}% context</TooltipContent>
    </Tooltip>
  )
}

export { ContextRing }
