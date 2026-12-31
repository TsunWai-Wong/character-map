"""The page that the browser shows after a ChatGPT sign-in."""

from html import escape


def build_login_page(title: str, message: str) -> str:
    """Build the page: the app's logo and name, then how the sign-in went.

    It loads no other file, because the web app may be at another address.

    Args:
        title: How it went, in a few words.
        message: What the user can do now.

    Returns:
        The page's HTML.
    """
    # The same drawing as in apps/web/components/logo.tsx.
    return f"""<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <title>{escape(title)} - Link</title>
    <style>
      html {{
        background: #fff;
        color-scheme: light;
      }}
      body {{
        display: grid;
        place-content: center;
        justify-items: center;
        box-sizing: border-box;
        min-height: 100vh;
        margin: 0;
        padding: 24px 24px 12vh;
        color: #1d1d1f;
        font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
        text-align: center;
        -webkit-font-smoothing: antialiased;
      }}
      .logo {{
        display: flex;
        align-items: center;
        gap: 18px;
      }}
      h1 {{
        margin: 48px 0 8px;
        font-size: 24px;
        font-weight: 600;
      }}
      p {{
        max-width: 380px;
        margin: 0;
        color: #6e6e73;
        font-size: 16px;
        line-height: 1.5;
        text-wrap: balance;
      }}
    </style>
  </head>
  <body>
    <div class="logo" role="img" aria-label="Link">
      <svg width="64" height="64" viewBox="0 0 64 64">
        <rect width="64" height="64" rx="15" fill="#14213D" />
        <path
          d="M7 38 C20 36 34.5 28 34.5 18.5 C34.5 13.5 31.5 11 27.5 11
            C21 11 18 18.5 18 27.5 C18 38.5 23 44 31 44 H48"
          fill="none"
          stroke="#FF7F32"
          stroke-width="7"
        />
        <path d="M57 44 L47 34 H37.1 L47.1 44 L37.1 54 H47 Z" fill="#FF7F32" />
      </svg>
      <svg width="99" height="48" viewBox="0 98 623 302" fill="#14213D">
        <rect x="0" y="100" width="54" height="300" />
        <circle cx="125" cy="129" r="31" />
        <rect x="98" y="184" width="54" height="216" />
        <path
          d="M196 184 H246 V213 C258 192 280 179 309 179 C357 179 386 211 386 262
            V400 H332 V274 C332 244 317 227 292 227 C267 227 250 245 250 276
            V400 H196 Z"
        />
        <rect x="430" y="100" width="54" height="300" />
        <path d="M457 292 L555 184 H623 L525 292 L623 400 H555 Z" />
      </svg>
    </div>
    <h1>{escape(title)}</h1>
    <p>{escape(message)}</p>
  </body>
</html>
"""
