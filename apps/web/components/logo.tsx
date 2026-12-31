import { cn } from "@workspace/ui/lib/utils"

// The app's icon: a handwritten l whose end is an arrow. The favicon and the
// Mac app's icon are the same drawing.
function LogoIcon({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 64 64" aria-hidden className={cn("shrink-0", className)}>
      <rect width="64" height="64" rx="15" fill="#14213D" />
      <path
        d="M7 38 C20 36 34.5 28 34.5 18.5 C34.5 13.5 31.5 11 27.5 11 C21 11 18 18.5 18 27.5 C18 38.5 23 44 31 44 H48"
        fill="none"
        stroke="#FF7F32"
        strokeWidth="7"
      />
      <path d="M57 44 L47 34 H37.1 L47.1 44 L37.1 54 H47 Z" fill="#FF7F32" />
    </svg>
  )
}

// The icon, then the name. The name is drawn, not typed, because no font has
// these letters.
function Logo() {
  return (
    <div
      role="img"
      aria-label="Link"
      className="flex items-center justify-center gap-3.5"
    >
      <LogoIcon className="size-12" />
      <svg width="74.3" height="36" viewBox="0 98 623 302" fill="#14213D">
        <rect x="0" y="100" width="54" height="300" />
        <circle cx="125" cy="129" r="31" />
        <rect x="98" y="184" width="54" height="216" />
        <path d="M196 184 H246 V213 C258 192 280 179 309 179 C357 179 386 211 386 262 V400 H332 V274 C332 244 317 227 292 227 C267 227 250 245 250 276 V400 H196 Z" />
        <rect x="430" y="100" width="54" height="300" />
        <path d="M457 292 L555 184 H623 L525 292 L623 400 H555 Z" />
      </svg>
    </div>
  )
}

export { Logo, LogoIcon }
