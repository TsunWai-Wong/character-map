import { Inter } from "next/font/google"
import Image from "next/image"

import { Button } from "@workspace/ui/components/button"
import { cn } from "@workspace/ui/lib/utils"

import logo from "./chatgpt-logo-white.svg"
import type { LoginStatus } from "./types"

// The routes in apps/api/src/login_routes.py.
const AUTH_URL = `${process.env.NEXT_PUBLIC_AGENT_API_URL}/auth`
const USAGE_URL = "https://chatgpt.com/settings/usage"

const UNCONFIRMED =
  "You are signed out here, but OpenAI did not confirm it. You can also disconnect the app in ChatGPT's settings."

const inter = Inter({ subsets: ["latin"], weight: "500" })

// OpenAI's approved black button. Its logo, font, colors, sizes and attribute
// are from developers.openai.com/siwc/website. It opens the browser's sign-in.
function SignInButton({ className }: { className?: string }) {
  return (
    <a
      href={`${AUTH_URL}/login`}
      target="_blank"
      rel="noreferrer"
      data-oai-siwc-button=""
      className={cn(
        "flex h-[45px] w-[242px] shrink-0 items-center justify-center gap-3 rounded-xl bg-black text-[15px] leading-[18px] text-white outline-none select-none focus-visible:ring-3 focus-visible:ring-ring/50",
        inter.className,
        className
      )}
    >
      <Image src={logo} alt="" />
      Continue with ChatGPT
    </a>
  )
}

// Says that the agent runs on the user's plan, above the message box.
function PlanBar({
  email,
  busy,
  onSignOut,
}: {
  email: string | null
  busy: boolean
  onSignOut: () => void
}) {
  return (
    <div className="flex items-center gap-1 px-4 text-xs text-am-secondary-label">
      <span title={email ?? undefined} className="mr-auto pl-2">
        Using ChatGPT plan
      </span>
      <Button
        variant="ghost"
        size="xs"
        nativeButton={false}
        render={<a href={USAGE_URL} target="_blank" rel="noreferrer" />}
      >
        Manage usage
      </Button>
      <Button variant="ghost" size="xs" disabled={busy} onClick={onSignOut}>
        Sign out
      </Button>
    </div>
  )
}

async function fetchLogin(): Promise<LoginStatus> {
  const response = await fetch(`${AUTH_URL}/status`)
  if (!response.ok) throw new Error("No login status")
  return response.json()
}

// Returns whether OpenAI confirmed it. The login on this computer always ends.
async function signOut(): Promise<boolean> {
  const response = await fetch(`${AUTH_URL}/login`, { method: "DELETE" })
  if (!response.ok) throw new Error("Not signed out")
  return (await response.json()).confirmed_by_openai
}

export { fetchLogin, PlanBar, SignInButton, signOut, UNCONFIRMED }
