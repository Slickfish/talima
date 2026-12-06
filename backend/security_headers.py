"""W16 part 3c — the security headers on every response (User application hardening; THREAT_MODEL.md).

Every HTTP response the app sends carries:
- a Content-Security-Policy: a console page's own (its nonce, `page_policy`), set by the page's handler, or else
  `DEFAULT_POLICY`, which loads nothing and frames nothing. Neither holds `'unsafe-inline'`.
- `X-Content-Type-Options: nosniff`, so a response is never read as a type it does not declare.
- `Referrer-Policy: no-referrer`, so no URL of the console's leaves in a Referer header.

`SecurityHeaders` is pure ASGI and touches only `http.response.start`, so a streamed response (`/chat`'s SSE) passes
through byte for byte. Installed outermost (after the identity gate), so the gate's refusals, the `/vendor` mount and
the framework's own responses carry the headers too. Not held: a 500 that Starlette's outermost error handler writes
for an unhandled exception, which is outside every user middleware.
"""
from __future__ import annotations

import re
import secrets

CSP = b"content-security-policy"
NOSNIFF = (b"x-content-type-options", b"nosniff")
REFERRER = (b"referrer-policy", b"no-referrer")
DEFAULT_POLICY = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
# The console's opening tags that take the page's nonce: every script (the import map among them) and style element.
_NONCED = re.compile(r"<(script|style)(?=[\s>])", re.I)


def new_nonce() -> str:
    """A fresh nonce for one response: 128 bits, base64url."""
    return secrets.token_urlsafe(16)


def page_policy(nonce: str) -> str:
    """A console page's policy: its own origin's files, and only the inline script and style elements that carry
    this response's nonce."""
    return (f"default-src 'self'; script-src 'self' 'nonce-{nonce}'; style-src 'self' 'nonce-{nonce}'; "
            "img-src 'self' data: blob:; font-src 'self'; connect-src 'self'; worker-src 'self' blob:; "
            "object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")


def nonced(html: str, nonce: str) -> str:
    """The page with this response's nonce on every script and style element it opens."""
    return _NONCED.sub(lambda m: f'<{m.group(1)} nonce="{nonce}"', html)


class SecurityHeaders:
    """The three headers on every HTTP response: a policy the handler set is kept (a page's, with its nonce), every
    other response gets `DEFAULT_POLICY`; `nosniff` and `no-referrer` replace whatever a handler set."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def sending(message):
            if message["type"] == "http.response.start":
                fixed = {NOSNIFF[0], REFERRER[0]}
                headers = [(k, v) for k, v in (message.get("headers") or []) if k.lower() not in fixed]
                if not any(k.lower() == CSP for k, _v in headers):
                    headers.append((CSP, DEFAULT_POLICY.encode("ascii")))
                message = {**message, "headers": headers + [NOSNIFF, REFERRER]}
            await send(message)

        await self.app(scope, receive, sending)
