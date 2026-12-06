"""W16 part 3c — the API documentation pages, plain (the operator's ruling of 27 November).

FastAPI's `/docs`, `/docs/oauth2-redirect` and `/redoc` served Swagger UI and ReDoc from cdn.jsdelivr.net at floating
versions, with an inline script. Under the security headers' policy (`backend/security_headers.py`) they no longer
rendered, and W16's table allows no third-party script at runtime. The three routes stay (S4 holds that the legacy
token keeps them) and each serves this one short page, with no script, no style and nothing from another host, under
the default policy: the OpenAPI document, the line on opening it in an OpenAPI tool for interactive use, and the
integration reference at its public URL (the instance does not serve the repository's documents).
"""
from __future__ import annotations

from html import escape

PATHS = ("/docs", "/docs/oauth2-redirect", "/redoc")
OPENAPI = "/openapi.json"
REFERENCE = "https://github.com/Slickfish/talima/blob/main/docs/INTEGRATION_REFERENCE.md"
TOOLS = "Swagger Editor, Postman, Insomnia"


def page(title: str, openapi_url: str = OPENAPI) -> str:
    """The page the three routes serve."""
    name, url = escape(title), escape(openapi_url)
    return (
        "<!doctype html>\n"
        '<html lang="en">\n'
        '<head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{name} — API</title></head>\n"
        "<body>\n"
        f"<h1>{name} API</h1>\n"
        f'<p>The API is described by its OpenAPI document, <a href="{url}">{url}</a>.</p>\n'
        f'<p id="openapi-tools">For interactive use, open {url} in any OpenAPI tool ({TOOLS}).</p>\n'
        f'<p>The integration reference: <a href="{REFERENCE}">docs/INTEGRATION_REFERENCE.md</a>.</p>\n'
        "</body>\n"
        "</html>\n"
    )
