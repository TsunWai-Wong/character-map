// Whether the agent needs a ChatGPT login, and whose it has. The server's copy
// is in apps/api/src/login_routes.py.
export type LoginStatus = {
  required: boolean
  signed_in: boolean
  email: string | null
  has_account: boolean
  uses_plan: boolean
}
