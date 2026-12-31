import { Logo } from "@/components/logo"

import { BoardList } from "./board-list"
import { SettingsMenu } from "./settings-menu"

export default function Page() {
  return (
    // The space at the bottom keeps the last row clear of the create button.
    <main className="mx-auto min-h-svh max-w-4xl px-6 pt-16 pb-24">
      <SettingsMenu />
      <Logo />
      <h1 className="mt-14 mb-4 text-2xl font-semibold text-am-label">
        All boards
      </h1>
      <BoardList />
    </main>
  )
}
