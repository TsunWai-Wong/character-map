"use client"

import { useEffect, useState } from "react"
import { Settings } from "lucide-react"

import { Button } from "@workspace/ui/components/button"
import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from "@workspace/ui/components/popover"

import {
  fetchLogin,
  SignInButton,
  signOut,
  UNCONFIRMED,
} from "@/components/chatgpt-login"
import type { LoginStatus } from "@/components/types"

function SettingsMenu() {
  return (
    <Popover>
      <PopoverTrigger
        render={<Button variant="ghost" size="icon-lg" />}
        aria-label="Settings"
        className="absolute top-3 right-3 text-am-label"
      >
        <Settings className="size-5" strokeWidth={1.9} />
      </PopoverTrigger>
      <PopoverContent align="end" className="gap-3 rounded-2xl p-4">
        <LoginSettings />
      </PopoverContent>
    </Popover>
  )
}

// Signs the user in to ChatGPT and out again.
function LoginSettings() {
  // Undefined until the server answers, and null if it doesn't.
  const [login, setLogin] = useState<LoginStatus | null>()
  const [warning, setWarning] = useState("")
  const [isBusy, setIsBusy] = useState(false)

  // The user signs in outside this page, so it asks again when they come back.
  useEffect(() => {
    const checkLogin = () =>
      fetchLogin()
        .catch(() => null)
        .then(setLogin)
    checkLogin()
    window.addEventListener("focus", checkLogin)
    return () => window.removeEventListener("focus", checkLogin)
  }, [])

  // Not a transition, because React would then hold back opening a board until
  // it is over.
  async function endLogin() {
    setIsBusy(true)
    try {
      setWarning((await signOut()) ? "" : UNCONFIRMED)
      setLogin(await fetchLogin())
    } catch {
      setWarning("Couldn't sign out. Try again.")
    }
    setIsBusy(false)
  }

  return (
    <>
      <h2 className="font-semibold text-am-label">ChatGPT account</h2>
      {login === null && (
        <p className="text-xs text-am-secondary-label">
          Couldn&apos;t reach the agent&apos;s server, so you can&apos;t sign in
          or out now.
        </p>
      )}
      {login?.signed_in && (
        <div className="flex items-center justify-between gap-2">
          <span
            title={login.email ?? undefined}
            className="truncate text-am-secondary-label"
          >
            {login.email ?? "Signed in"}
          </span>
          <Button variant="secondary" disabled={isBusy} onClick={endLogin}>
            Sign out
          </Button>
        </div>
      )}
      {login && !login.signed_in && (
        <>
          <p className="text-xs text-am-secondary-label">
            {login.required
              ? "The agent runs on your ChatGPT plan. You can edit maps without it."
              : "The agent already works with an API key, so signing in is optional."}
          </p>
          <SignInButton className="w-full" />
        </>
      )}
      {warning && (
        <p role="alert" className="text-xs text-am-red">
          {warning}
        </p>
      )}
    </>
  )
}

export { SettingsMenu }
