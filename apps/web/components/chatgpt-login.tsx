import { Inter } from "next/font/google"
import Image from "next/image"

import { Button } from "@workspace/ui/components/button"
import { cn } from "@workspace/ui/lib/utils"

import logo from "./chatgpt-logo-white.svg"
import type { LoginStatus } from "./types"

// The routes in apps/api/src/login_routes.py.
const AUTH_URL = `${process.env.NEXT_PUBLIC_AGENT_API_URL}/auth`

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

// For under the sign-in button, which takes only the account that signed in
// before. Once this sign-in works, the app forgets that account.
function OtherAccountLink() {
  return (
    <Button
      variant="ghost"
      size="xs"
      nativeButton={false}
      render={
        <a
          href={`${AUTH_URL}/login?other_account=true`}
          target="_blank"
          rel="noreferrer"
        />
      }
      className="text-am-secondary-label"
    >
      Use another account
    </Button>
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

export { fetchLogin, OtherAccountLink, SignInButton, signOut }
