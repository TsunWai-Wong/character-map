"""The routes that sign the user in to ChatGPT and out again."""

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import BaseModel

from agent.providers.chatgpt_login import ChatGPTLogin, LoginFailed
from src.login_page import build_login_page


class LoginStatus(BaseModel):
    """Whether the agent needs a ChatGPT login, and whose it has."""

    required: bool
    signed_in: bool
    email: str | None
    # Whether an account has signed in before, so there is one to switch from.
    has_account: bool
    # Whether the agent now runs on the ChatGPT plan, before any other model.
    uses_plan: bool


class SignOutResult(BaseModel):
    """How signing out went. It always ends the login on this computer."""

    confirmed_by_openai: bool


def build_login_routes(
    login: ChatGPTLogin, required: bool, prefers_plan: bool
) -> APIRouter:
    """Build the routes. The browser opens the first two, and the app the rest.

    Args:
        login: The login.
        required: Whether the agent can't answer without it.
        prefers_plan: Whether the agent uses the ChatGPT plan once signed in.

    Returns:
        The routes.
    """
    routes = APIRouter(prefix="/auth", dependencies=[Depends(_require_local)])

    @routes.get("/login")
    def start_login(request: Request, other_account: bool = False) -> RedirectResponse:
        """Send the browser to OpenAI's sign-in page."""
        port = request.scope["server"][1]
        # OpenAI takes 127.0.0.1 only, not localhost.
        return RedirectResponse(
            login.start_login(f"http://127.0.0.1:{port}/auth/callback", other_account)
        )

    @routes.get("/callback")
    def finish_login(request: Request) -> HTMLResponse:
        """Save the login that OpenAI sent the browser back with."""
        try:
            login.finish_login(request.query_params)
        except LoginFailed as error:
            page = build_login_page("The sign-in did not work", str(error))
            return HTMLResponse(page, status_code=400)
        return HTMLResponse(
            build_login_page("You are signed in", "You can close this tab.")
        )

    @routes.get("/status")
    def get_status() -> LoginStatus:
        """Say whether the user is signed in."""
        email = login.get_email()
        return LoginStatus(
            required=required,
            signed_in=email is not None,
            email=email or None,
            has_account=login.has_account(),
            uses_plan=prefers_plan and email is not None,
        )

    @routes.delete("/login")
    def sign_out() -> SignOutResult:
        """End the login."""
        return SignOutResult(confirmed_by_openai=login.sign_out())

    return routes


def _require_local(request: Request) -> None:
    """Refuse other computers, because the login pays for every model call.

    The host name is checked too, so a website cannot point its own name here.
    """
    client = request.client.host if request.client else ""
    if client not in ("127.0.0.1", "::1") or request.url.hostname not in (
        "127.0.0.1",
        "localhost",
    ):
        raise HTTPException(403, "Sign in on the computer that runs the app.")
