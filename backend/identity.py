"""W4 part 1 — the identity boundary: who a request is taken to be from
(run/specs/W4.md S2, D1 to D9).

`NEXUS_AUTH_MODE` selects one of two gates. It is decided once, at the
factory (`backend.server.create_app` reads it and keeps the result on
`app.state`), never at import and never per request:

    token   (unset or empty) today's gate, byte for byte: the bearer token on
            the writers and the evidence reads, every other GET open under the
            localhost posture, and who a request is from asserted in its body.
    proxy   an identity proxy in front (Tailscale Serve, Cloudflare Access, a
            pod's reverse proxy) authenticates the person and passes their
            login in one header; this process answers only for its configured
            owner, and only to a loopback peer. NEXUS authenticates nobody.

Any other value is refused by name before anything is opened (`start.py`:
exit 2, nothing launched; the console's factory: the reason on stderr, exit 2).
A deployment may declare the one mode it runs in, `NEXUS_AUTH_MODE_REQUIRED`
(W16-B33: the hosted compose services carry `proxy`, each one tester's, so a
service edited into token mode does not start, its tester set or not); any
other mode in force is refused the same way, as is a value that names no mode.
MCP has no HTTP app and no peer: nothing under `backend/mcp/` reads these
settings or imports this module (tests/test_w4_identity.py, I15).

THE RULE IN PROXY MODE, IN D2'S ORDER, applied by `IdentityGate` to every
HTTP request the app serves but the exact paths /health and /healthz:
  1. the peer (`scope["client"]`) is a loopback address with a real port, and
     not an address the request's X-Forwarded-For names, else 401;
  2. the identity header arrives exactly once and is non-empty once the
     spaces and tabs around it are trimmed, else 401;
  3. no owner configured is 403 "owner not set", never adoption;
  4. a login that is not the owner's, compared exactly, is 403;
  5. an unsafe request (any method but GET, HEAD and OPTIONS) that a browser
     sent from another site is 403 (W4's close, V1): its Sec-Fetch-Site is
     present and is not `same-origin`, or it carries an Origin and no
     Sec-Fetch-Site. The owner's own browser is the case this step is for,
     so it comes after the owner checks.
With no owner, then, a request the first two rules refuse is still 401 and
every other is 403; none is accepted. On success the established identity
is left on the scope under one key (`SCOPE_KEY`). `require_token` in
backend/server.py requires it in proxy mode, so a gated route refuses even if
the gate were missing (D3).

"EXACTLY" (W4's close, V2 and V6). The login is compared with the owner's by
`!=` and nothing else: no case folding, no normalisation, no splitting on a
comma. The only characters trimmed are HTTP's optional whitespace, space and
horizontal tab (RFC 9110's OWS), from the header's value and from
NEXUS_OWNER_IDENTITY alike. Python's `str.strip()` also removes U+00A0,
U+2003, U+3000 and the rest of Unicode's whitespace, so with it the owner's
login padded with one of those was taken as the owner's (the verifier's V6,
on a real socket: h11 passes those characters' UTF-8 bytes as they came).

WHY THE CROSS-SITE STEP READS SEC-FETCH-SITE (W4's close, V1). In proxy mode
the identity is ambient: the proxy attaches the tester's login to every
request the tester's browser sends, so a page from another site that the
tester opens could post to NEXUS as the tester (the verifier forged
/kb/seed/offline?confirmed=true, /kb/trails/backfill/confirm?confirmed=true
and /kairos/cycle with a plain form). The rule does not compare Origin with
the console's own origin: the Host rule (W16 part 4d) reads Host and refuses
an Origin naming another host, but the scheme and the port the browser was
served on are the proxy's to know. The browser knows them, and says what it
found in Sec-Fetch-Site (Chrome 76, Firefox 90, Safari 16.4
and later); the console's own fetches say `same-origin`. A client that is no
browser (curl, the operator's scripts, the simulated UAT) sends neither
header and is not refused. A browser too old to send Sec-Fetch-Site sends
Origin on a POST and is refused: the step fails closed. GET and HEAD are left
as they are: no GET route writes, and no response carries CORS headers, so a
page from another site cannot read one. Token mode has no such step: a page
from another site cannot attach the bearer.

WHY THE PEER RULE NAMES X-FORWARDED-FOR (D6, and what W4's build measured).
uvicorn wraps the app in `ProxyHeadersMiddleware` unless it is started with
`--no-proxy-headers`; for a peer it trusts, it replaces `scope["client"]`
with an address from X-Forwarded-For and keeps the original nowhere. D6
refuses port 0, which such a peer used to carry and no socket does. uvicorn
0.54.0 parses `host:port` and `[v6]:port` entries and carries the port too:
a remote peer sending `X-Forwarded-For: 127.0.0.1:4444` to a launch that
trusts every address reaches the app as ('127.0.0.1', 4444). So the rule
also refuses a peer equal to an address the request's X-Forwarded-For names,
each entry parsed as that middleware parses it. Under start.py's launch
(`--no-proxy-headers`) the peer is the socket's own, and a real proxy's
X-Forwarded-For names its client, never the proxy's own connection.

THE HOST RULE, IN BOTH MODES (W16 part 4d, the operator's ruling of 28
November; run/specs/W16.md E17 to E19). A web page whose host name an attacker
rebinds to this machine is, to the browser, the console's own origin, and
before part 4d nothing read `Host`: such a page fetched the console, took its
session and wrote. So a request is answered only when it carries exactly one
non-empty Host that names the instance, `localhost`, `127.0.0.1` or `[::1]`
on the port the request arrived at (`scope["server"]`; a Host with no port is
port 80), or an entry of `NEXUS_ALLOWED_HOSTS`, and every Origin it carries
names the same (`null` names nothing). `HostGate` applies it to the console,
outside the proxy-mode gate; the interceptor calls `host_refused` at the top
of every request. `NEXUS_ALLOWED_HOSTS` is how a deployment behind Caddy or an
identity proxy declares the names its clients use: `host[:port]` entries
separated by commas, compared in lower case; a name with no port matches it
on any port (behind a proxy the port is the published one, which this
process cannot know), `name:port` that port only. An empty entry, a wildcard
(`*`, or a name that begins with `.`), a scheme, a path, a user or a port
outside 1 to 65535 is refused by name at startup, having opened nothing.

THE HEADERS ARE READ IN ONE FUNCTION (D5): `read_request_headers`, one pass
over `scope["headers"]` for the identity header, the forwarded-for entries
the peer rule needs, Sec-Fetch-Site and Origin for the cross-site step,
Host for the Host rule, and whether a proxy's header arrived (W16-B31). No refusal echoes a presented login, origin or host,
and nothing here logs one.

Standard library only, the shape of `backend/providers/backends.py`:
`start.py` imports this before its dependency check.
"""
from __future__ import annotations

import ipaddress
import json
import os
import re
from dataclasses import dataclass

MODE_SETTING = "NEXUS_AUTH_MODE"
# W16-B33 (a), the operator's ruling of 5 December — the marker a deployment carries for the one mode it runs in.
REQUIRED_SETTING = "NEXUS_AUTH_MODE_REQUIRED"
HEADER_SETTING = "NEXUS_IDENTITY_HEADER"
OWNER_SETTING = "NEXUS_OWNER_IDENTITY"
TOKEN, PROXY = "token", "proxy"
KNOWN_MODES = (TOKEN, PROXY)
DEFAULT_HEADER = "Tailscale-User-Login"
# start.py's EXIT_USAGE, the same number: a wrong setting is a usage error.
EXIT_AUTH_CONFIG = 2
# The only paths proxy mode leaves open (D2): liveness for a container's
# HEALTHCHECK and a monitor. They carry no belief content.
OPEN_PATHS = frozenset({"/health", "/healthz"})
# Where the gate leaves the established identity on the ASGI scope.
SCOPE_KEY = "nexus.identity"
FORWARDED_FOR = b"x-forwarded-for"
# W4's close (V1): the two headers the cross-site step reads, as an ASGI scope carries them.
FETCH_SITE = b"sec-fetch-site"
ORIGIN = b"origin"
# The methods the cross-site step leaves alone. No GET route writes; OPTIONS finds no CORS headers.
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
# The one Sec-Fetch-Site value a browser sends for a request from the console's own pages.
SAME_ORIGIN = "same-origin"
# W16-B31 — the headers a proxy adds to a request it relays, any value: a request that carries one came through a
# proxy, even from a loopback peer (Caddy on the same host adds X-Forwarded-For by default), so it is not this
# machine's own client. Every X-Forwarded-* header counts, whatever follows the prefix. The last two lines of the set
# are the verifier's S12: names a CDN, a load balancer or a mesh adds (Envoy, Fastly, Cloudflare's CDN-Loop, an ingress's
# X-Original-Forwarded-For). A relay that adds none of these (a TCP relay such as `ssh -L` or `socat`, or nginx's
# `proxy_pass` with no forwarding header set) is not seen: THREAT_MODEL.md says so.
RELAYED_HEADERS = frozenset({b"forwarded", b"via", b"x-real-ip", b"x-client-ip", b"true-client-ip",
                             b"cf-connecting-ip",
                             b"x-forwarded", b"forwarded-for", b"client-ip", b"x-cluster-client-ip", b"fastly-client-ip",
                             b"x-original-forwarded-for", b"x-envoy-external-address", b"cdn-loop"})
RELAYED_PREFIX = b"x-forwarded-"
# W4's close (V6): HTTP's optional whitespace (RFC 9110, OWS: space and horizontal tab), the only
# characters trimmed from the identity header's value and from NEXUS_OWNER_IDENTITY.
OWS = " \t"
# RFC 9110's token: what an HTTP field name is made of.
_FIELD_NAME = re.compile(r"[!#$%&'*+\-.^_`|~0-9A-Za-z]+")
# A websocket is refused before it is accepted: close code 1008, policy.
WEBSOCKET_REFUSED = 1008
# W16 part 4d — the Host rule's setting, the header it reads, and the instance's own names, answered on the port a
# request arrived at (a Host with no port is HTTP's default).
HOSTS_SETTING = "NEXUS_ALLOWED_HOSTS"
HOST = b"host"
OWN_NAMES = frozenset({"localhost", "127.0.0.1", "[::1]"})
DEFAULT_HTTP_PORT = 80
_DNS_NAME = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)*")
_PORT = re.compile(r"[0-9]{1,5}")

# The refusals: fixed sentences. None names a presented value.
NOT_LOOPBACK = "unauthorized: proxy mode accepts a request only from a loopback peer"
REWRITTEN = ("unauthorized: proxy mode accepts a request only from a loopback peer, and this peer was "
             "rewritten from a forwarded header (its port is 0, or it is an address X-Forwarded-For names): "
             "uvicorn must be started without proxy headers (--no-proxy-headers), as start.py starts it "
             "in proxy mode")
NO_IDENTITY = "unauthorized: no identity: the identity header must arrive exactly once, non-empty"
OWNER_NOT_SET = ("owner not set: NEXUS_OWNER_IDENTITY is unset, so this process answers for no one "
                 "and never adopts a login")
NOT_OWNER = "forbidden: the identity is not this instance's owner"
CROSS_SITE = ("forbidden: proxy mode accepts a request that can change state (any method but GET, HEAD and "
              "OPTIONS) from a browser only when the browser says it came from this site's own pages "
              "(Sec-Fetch-Site: same-origin); this one came from another site, or from a browser that does not say")
# require_token's, in proxy mode, when no verdict is on the request.
NO_ESTABLISHED = "unauthorized: no identity was established for this request (proxy mode)"
# W16 part 4d — the Host rule's refusal, by name; like the others it names no presented value.
HOST_REFUSAL = "host_not_allowed"
HOST_REFUSED = ("forbidden: this request is addressed to a name that is not this instance's: its Host, or an Origin "
                "it carries, names neither localhost, 127.0.0.1 nor [::1] on the port it arrived at, nor a name "
                "NEXUS_ALLOWED_HOSTS declares; nothing was run")

# GET /whoami's note, per mode.
NOTES = {
    TOKEN: ("token mode: the bearer token gates the writers and the evidence reads; who a request is from "
            "is what its body asserts, recorded and never authenticated"),
    PROXY: ("proxy mode: this process took the login from the identity header of a loopback peer and "
            "answers only for its configured owner; the proxy authenticated the person, NEXUS did not"),
}


class AuthConfigError(ValueError):
    """The identity settings do not describe a gate NEXUS can build. The
    console's factory prints it and leaves with `EXIT_AUTH_CONFIG`, having
    opened nothing; start.py refuses it first, as a usage error."""


class UnknownAuthMode(AuthConfigError):
    """`NEXUS_AUTH_MODE` names no mode NEXUS has."""


class BadIdentityHeader(AuthConfigError):
    """Proxy mode's `NEXUS_IDENTITY_HEADER` is not an HTTP field name, so no
    request could ever carry it."""


class AuthModeNotAllowed(AuthConfigError):
    """`NEXUS_AUTH_MODE_REQUIRED` names a mode and another is in force, or it names no mode NEXUS has (W16-B33).
    The hosted compose services carry `proxy`: one edited into token mode does not start, whoever its tester is."""


class OwnerWithoutProxy(AuthConfigError):
    """`NEXUS_OWNER_IDENTITY` is set and the mode is token (W16 part 7d). An owner's login is checked in proxy mode
    only, so these settings name an owner and would admit whoever holds the token or the console's session."""


class BadAllowedHosts(AuthConfigError):
    """`NEXUS_ALLOWED_HOSTS` is not a closed list of `host[:port]` values
    (W16 part 4d): an empty entry, a wildcard, a scheme, a path, a user or a
    port outside 1 to 65535."""


@dataclass(frozen=True)
class IdentityConfig:
    """The three settings as the factory read them (Law 1: replaced, never
    mutated). `header` is the name as written; matching is case-insensitive,
    as HTTP field names are."""
    mode: str
    header: str
    owner: "str | None"
    # W16 part 4d — NEXUS_ALLOWED_HOSTS as read: (name in lower case, port or None) per entry, in order.
    hosts: tuple = ()

    @property
    def is_proxy(self) -> bool:
        return self.mode == PROXY

    @property
    def owner_set(self) -> bool:
        return bool(self.owner)

    @property
    def header_key(self) -> bytes:
        """The name as an ASGI scope carries it: lower case, bytes."""
        return self.header.lower().encode("latin-1", "replace")


def _trimmed(value: str) -> str:
    """`value` with the spaces and tabs at either end removed, and nothing
    else (V6): never `str.strip()`, which also removes U+00A0, U+2003,
    U+3000 and the rest of Unicode's whitespace."""
    return value.strip(OWS)


def auth_mode_name(environ=None) -> str:
    """The setting, stripped and lowered; unset or empty is `token`."""
    environ = os.environ if environ is None else environ
    return (environ.get(MODE_SETTING) or "").strip().lower() or TOKEN


def _header_name(environ) -> str:
    return (environ.get(HEADER_SETTING) or "").strip() or DEFAULT_HEADER


def auth_config_reason(environ=None) -> "str | None":
    """Why the factory would refuse these settings, else None: a mode NEXUS
    does not know (named, with the two that exist), in proxy mode an
    identity header no request could carry, a mode the deployment's marker
    does not allow (W16-B33: `required_mode_reason`), in token mode an owner
    (W16 part 7d: `owner_reason`), or a `NEXUS_ALLOWED_HOSTS` that
    is not a closed list of host[:port] values (W16 part 4d). One text for
    start.py's checks, the interceptor's and the factory's exception."""
    environ = os.environ if environ is None else environ
    return (_gate_reason(environ) or required_mode_reason(environ) or owner_reason(environ)
            or allowed_hosts_reason(environ))


def required_mode_reason(environ=None) -> "str | None":
    """Why the mode in force is refused by the deployment's marker, else None (W16-B33, option (a)).
    `NEXUS_AUTH_MODE_REQUIRED` unset or empty requires nothing. Set, it names the one mode this deployment runs in,
    trimmed, in any case: a value that names no mode is refused, and so is any other mode in force. The hosted
    compose services carry `proxy`: each answers one tester, signed in by the identity proxy, so token mode there
    would answer whoever its relay lets through, its tester set or not. Read before the owner rule: a service the
    marker refuses is told its mode is not its to choose, never to unset its owner. The text names both settings
    and no owner."""
    environ = os.environ if environ is None else environ
    required = (environ.get(REQUIRED_SETTING) or "").strip().lower()
    if not required:
        return None
    if required not in KNOWN_MODES:
        return (f"{REQUIRED_SETTING}={environ.get(REQUIRED_SETTING)!r} names no auth mode NEXUS knows "
                f"({', '.join(KNOWN_MODES)}): it declares the one mode a deployment runs in")
    mode = auth_mode_name(environ)
    if mode != required:
        return (f"{REQUIRED_SETTING} is {required} and {MODE_SETTING} is {mode}: this deployment declares that it "
                f"runs in {required} mode alone (the hosted compose services do: each answers one tester, signed in "
                f"by the identity proxy), so it does not start in {mode} mode. Set {MODE_SETTING}={required} "
                f"(docs/DEPLOY.md)")
    return None


def owner_reason(environ=None) -> "str | None":
    """Why an owner is refused in token mode, else None (W16 part 7d; the Essential Eight's multi-factor row).
    NEXUS has no logins: an owner's login is the identity proxy's word, read in proxy mode alone. Token mode with
    an owner set would name an owner and check none, which is the hosted profile without its gate: each of its
    services declares its tester as its owner. The text names both settings and never the owner's value."""
    environ = os.environ if environ is None else environ
    if auth_mode_name(environ) == TOKEN and _trimmed(environ.get(OWNER_SETTING) or ""):
        return (f"{OWNER_SETTING} is set and {MODE_SETTING} is {TOKEN}: an owner's login is checked only in "
                f"{PROXY} mode, so this process would name an owner and answer whoever holds its token. Set "
                f"{MODE_SETTING}={PROXY} behind an identity proxy (docs/DEPLOY.md), or unset {OWNER_SETTING}")
    return None


def _gate_reason(environ) -> "str | None":
    """The mode's and the identity header's reason, else None."""
    name = auth_mode_name(environ)
    if name not in KNOWN_MODES:
        return (f"{MODE_SETTING}={environ.get(MODE_SETTING)!r} is not an auth mode NEXUS knows "
                f"({', '.join(KNOWN_MODES)})")
    if name == PROXY and not _FIELD_NAME.fullmatch(_header_name(environ)):
        return (f"{HEADER_SETTING}={environ.get(HEADER_SETTING)!r} is not an HTTP header name, so no "
                f"request could carry it")
    return None


def identity_config(environ=None) -> IdentityConfig:
    """The settings, read now (the factory's call, never an import's).
    Raises `UnknownAuthMode`, `BadIdentityHeader`, `AuthModeNotAllowed`, `OwnerWithoutProxy` or `BadAllowedHosts`
    by name."""
    environ = os.environ if environ is None else environ
    reason = _gate_reason(environ)
    if reason is not None and auth_mode_name(environ) not in KNOWN_MODES:
        raise UnknownAuthMode(reason)
    if reason is not None:
        raise BadIdentityHeader(reason)
    not_allowed = required_mode_reason(environ)
    if not_allowed is not None:
        raise AuthModeNotAllowed(not_allowed)
    owned = owner_reason(environ)
    if owned is not None:
        raise OwnerWithoutProxy(owned)
    hosts_reason = allowed_hosts_reason(environ)
    if hosts_reason is not None:
        raise BadAllowedHosts(hosts_reason)
    # The owner is trimmed as the header's value is, spaces and tabs only (V6), so the two compare exactly.
    return IdentityConfig(mode=auth_mode_name(environ), header=_header_name(environ),
                          owner=_trimmed(environ.get(OWNER_SETTING) or "") or None,
                          hosts=tuple(_authority(entry) for entry in _host_entries(environ)))


# ---------------------------------------------------------------------------
# W16 part 4d — the names a request may be addressed to
# ---------------------------------------------------------------------------

def _authority(text: str) -> "tuple[str, int | None] | None":
    """`host[:port]` as a Host header or a declared entry writes it, as (the name in lower case, the port or None);
    None when it is not one. The name is an IPv6 address in brackets, an IPv4 address or a DNS name (ASCII letters,
    digits and hyphens, in dot-separated labels); the port is 1 to 65535, in ASCII digits."""
    value = text.strip(OWS).lower()
    if value.startswith("["):
        end = value.find("]")
        if end < 0:
            return None
        name, rest = value[:end + 1], value[end + 1:]
        try:
            ipaddress.IPv6Address(name[1:-1])
        except ValueError:
            return None
    else:
        name, colon, port = value.partition(":")
        rest = colon + port
        if not _DNS_NAME.fullmatch(name):
            return None
    if not rest:
        return name, None
    if not rest.startswith(":") or not _PORT.fullmatch(rest[1:]) or not 1 <= int(rest[1:]) <= 65535:
        return None
    return name, int(rest[1:])


def _host_entries(environ) -> list:
    """NEXUS_ALLOWED_HOSTS's entries as written, each stripped of spaces and tabs; [] when unset or blank."""
    raw = environ.get(HOSTS_SETTING) or ""
    return [] if not raw.strip(OWS) else [entry.strip(OWS) for entry in raw.split(",")]


def allowed_hosts_reason(environ=None) -> "str | None":
    """Why NEXUS_ALLOWED_HOSTS is refused, by name, else None (unset or blank declares no name)."""
    environ = os.environ if environ is None else environ
    raw = environ.get(HOSTS_SETTING)
    for entry in _host_entries(environ):
        why = None
        if not entry:
            why = "an empty entry (two commas together, or one at an end)"
        elif "*" in entry or entry.startswith("."):
            why = f"{entry!r} is a wildcard; each name is declared on its own"
        elif "://" in entry or "/" in entry or "@" in entry:
            why = f"{entry!r} is not host[:port]: no scheme, path or user"
        elif _authority(entry) is None:
            why = f"{entry!r} is not host[:port]: a name or an address, and a port from 1 to 65535"
        if why:
            return (f"{HOSTS_SETTING}={raw!r} is not a closed list of host[:port] values separated by commas: "
                    f"{why}")
    return None


def allowed_hosts(environ=None) -> tuple:
    """NEXUS_ALLOWED_HOSTS as the rule reads it, each entry `name` or `name:port` in lower case, in order; raises
    `BadAllowedHosts` by name."""
    environ = os.environ if environ is None else environ
    reason = allowed_hosts_reason(environ)
    if reason is not None:
        raise BadAllowedHosts(reason)
    return tuple(name if port is None else f"{name}:{port}"
                 for name, port in (_authority(entry) for entry in _host_entries(environ)))


def _origin_authority(origin: str) -> "tuple[str, int | None] | None":
    """An Origin's `host[:port]`, or None: `null`, a scheme that is not http or https, or anything with a path."""
    scheme, sep, rest = origin.strip(OWS).partition("://")
    if not sep or scheme.lower() not in ("http", "https") or not rest or "/" in rest or "@" in rest:
        return None
    return _authority(rest)


def _arrived_at(scope) -> "int | None":
    """The port the request arrived at (`scope["server"]`), or None: a Unix socket, or no server address."""
    server = scope.get("server")
    if not isinstance(server, (tuple, list)) or len(server) != 2:
        return None
    port = server[1]
    return port if isinstance(port, int) and not isinstance(port, bool) else None


def _names_the_instance(authority, port, hosts) -> bool:
    if authority is None:
        return False
    name, given = authority
    if name in OWN_NAMES and port is not None and (DEFAULT_HTTP_PORT if given is None else given) == port:
        return True
    return any(name == declared and (fixed is None or fixed == given) for declared, fixed in hosts)


def host_refused(config: IdentityConfig, scope) -> bool:
    """Whether the Host rule refuses this request: anything but exactly one Host naming the instance, or an Origin
    that does not (W16 part 4d). Read through `read_request_headers`, like every request header."""
    headers = read_request_headers(scope, config.header_key)
    port = _arrived_at(scope)
    if len(headers.host) != 1 or not _names_the_instance(_authority(headers.host[0]), port, config.hosts):
        return True
    return not all(_names_the_instance(_origin_authority(o), port, config.hosts) for o in headers.origin)


# ---------------------------------------------------------------------------
# The peer
# ---------------------------------------------------------------------------

def _peer(client) -> "tuple[str, int] | None":
    """`scope["client"]` as (host, port) when it is a pair of a string and an
    integer (a bool is not a port), else None: no client, a Unix socket's
    path, anything else an ASGI server might hand over."""
    if not isinstance(client, (tuple, list)) or len(client) != 2:
        return None
    host, port = client
    if not isinstance(host, str) or not isinstance(port, int) or isinstance(port, bool):
        return None
    return host, port


def is_loopback_address(host: str) -> bool:
    """127.0.0.0/8, ::1, or an IPv4-mapped loopback (::ffff:127.0.0.1), the
    last unwrapped here so the answer does not depend on the Python patch
    version's reading of it. A host name, `testclient` or anything
    unparseable is not."""
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped is not None:
        address = address.ipv4_mapped
    return address.is_loopback


def is_loopback_peer(client) -> bool:
    """A loopback address with a real port (1 to 65535): port 0 is no
    socket's. A peer uvicorn rewrote from X-Forwarded-For keeps the port its
    entry names (0.54.0, `_forwarded_address` below), so the rules that need
    to know of a rewrite read the request's headers too."""
    peer = _peer(client)
    return peer is not None and 0 < peer[1] <= 65535 and is_loopback_address(peer[0])


def _forwarded_address(entry: str) -> tuple[str, int]:
    """One X-Forwarded-For entry as uvicorn's ProxyHeadersMiddleware turns
    it into a peer (0.54.0's `_parse_host_port`): a bare address with port 0,
    `host:port`, `[v6]:port`; anything malformed whole, with port 0."""
    if entry.startswith("["):
        end = entry.find("]")
        if end == -1:
            return entry, 0
        host, rest = entry[1:end], entry[end + 1:]
        if not rest:
            return host, 0
        if not rest.startswith(":"):
            return entry, 0
        try:
            return host, int(rest[1:])
        except ValueError:
            return host, 0
    if entry.count(":") == 1:
        host, port = entry.rsplit(":", 1)
        try:
            return host, int(port)
        except ValueError:
            return entry, 0
    return entry, 0


# ---------------------------------------------------------------------------
# The one reader of a request's headers
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class RequestHeaders:
    """What the gate needs from a request's headers: the identity header's
    value (None unless it arrived exactly once, as UTF-8 text, non-empty once
    the spaces and tabs around it are trimmed), the addresses its
    X-Forwarded-For entries name, and, for the cross-site step (W4's close),
    every Sec-Fetch-Site value in arrival order (each trimmed as a field
    value is) and every Origin value, as they came; and, for the Host rule
    (W16 part 4d), every Host value as it came. An absent header is ().
    `relayed` (W16-B31): whether any header a proxy adds arrived
    (RELAYED_HEADERS, or a name beginning X-Forwarded-)."""
    identity: "str | None"
    forwarded: frozenset
    fetch_site: tuple = ()
    origin: tuple = ()
    host: tuple = ()
    relayed: bool = False


def read_request_headers(scope, header_key: bytes) -> RequestHeaders:
    """THE one function that reads a request's headers (D5): one pass over
    the ASGI scope's header list, for the identity header (`header_key`,
    lower case), the forwarded-for entries, Sec-Fetch-Site, Origin and, for
    the Host rule in both modes, Host. Nothing else in the backend but the
    bearer's `require_token` reads a request's headers
    (tests/test_w4_identity.py, I7)."""
    identity_values, forwarded_values, fetch_site, origin, host = [], [], [], [], []
    relayed = False
    for name, value in scope.get("headers") or ():
        name = bytes(name).lower()
        if name in RELAYED_HEADERS or name.startswith(RELAYED_PREFIX):
            relayed = True
        if name == header_key:
            identity_values.append(bytes(value))
        if name == FORWARDED_FOR:
            forwarded_values.append(bytes(value).decode("latin-1"))
        if name == FETCH_SITE:
            fetch_site.append(_trimmed(bytes(value).decode("latin-1")))
        if name == ORIGIN:
            origin.append(bytes(value).decode("latin-1"))
        if name == HOST:
            host.append(bytes(value).decode("latin-1"))
    identity = None
    if len(identity_values) == 1:
        try:
            identity = _trimmed(identity_values[0].decode("utf-8")) or None
        except UnicodeDecodeError:
            identity = None
    entries = ", ".join(forwarded_values).split(",") if forwarded_values else []
    return RequestHeaders(identity=identity,
                          forwarded=frozenset(_forwarded_address(e.strip()) for e in entries),
                          fetch_site=tuple(fetch_site), origin=tuple(origin), host=tuple(host), relayed=relayed)


def is_local_console_client(scope) -> bool:
    """W16-B31 — whether a request comes from this machine's own client: a loopback peer with a real port (1 to
    65535; port 0 is no socket's) whose request carries none of the headers a proxy adds (`RELAYED_HEADERS`, or any
    X-Forwarded-*). A peer uvicorn's proxy-headers middleware rewrote from X-Forwarded-For keeps the port its entry
    names (0.54.0: `127.0.0.1:5555` arrives as ('127.0.0.1', 5555)); it is not local because that header stays in
    the request. Only such a client is given the console's session by its pages; a client beyond loopback is asked
    for the token. Read through the one reader of a request's headers (D5)."""
    if not is_loopback_peer(scope.get("client")):
        return False
    return not read_request_headers(scope, DEFAULT_HEADER.lower().encode()).relayed


# ---------------------------------------------------------------------------
# The decision, and the gate that applies it
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class EstablishedIdentity:
    """The login this process took the request to be from. How it was
    established is the record's vocabulary, not this module's:
    `backend/memory/lineage.py`'s IDENTITY_MECHANISMS (`proxy` for a login
    this gate established), mapped in one place, `server._identity_mechanism_of`
    (W4 part 1b, which removed a second spelling read by nothing)."""
    login: str


@dataclass(frozen=True)
class Refusal:
    status: int
    detail: str


def is_cross_site(method, headers: RequestHeaders) -> bool:
    """W4's close (V1): whether a request may change state and a browser
    sent it from another site. A safe method (GET, HEAD, OPTIONS) never is.
    Any other is when Sec-Fetch-Site arrived and is not exactly one
    `same-origin` (`cross-site`, `same-site`, `none`, any other value, or
    the header twice), or when no Sec-Fetch-Site arrived and an Origin did
    (a browser too old to send Sec-Fetch-Site: refused, failing closed). A
    request with neither header is from a client that is no browser."""
    if method in SAFE_METHODS:
        return False
    if headers.fetch_site:
        return headers.fetch_site != (SAME_ORIGIN,)
    return bool(headers.origin)


def decide(config: IdentityConfig, scope) -> "EstablishedIdentity | Refusal":
    """D2's rule, in its order, for one HTTP request, and the cross-site
    step after the owner checks (W4's close)."""
    headers = read_request_headers(scope, config.header_key)
    peer = _peer(scope.get("client"))
    rewritten = peer is not None and (peer[1] == 0 or peer in headers.forwarded)
    if peer is None or rewritten or not is_loopback_peer(peer):
        return Refusal(401, REWRITTEN if rewritten else NOT_LOOPBACK)
    if headers.identity is None:
        return Refusal(401, NO_IDENTITY)
    if not config.owner:
        return Refusal(403, OWNER_NOT_SET)
    if headers.identity != config.owner:
        return Refusal(403, NOT_OWNER)
    if is_cross_site(scope.get("method"), headers):
        return Refusal(403, CROSS_SITE)
    return EstablishedIdentity(login=headers.identity)


def identity_on_scope(scope) -> "EstablishedIdentity | None":
    """The gate's verdict on this request, if it established one."""
    value = scope.get(SCOPE_KEY)
    return value if isinstance(value, EstablishedIdentity) else None


async def _refuse(send, refusal: Refusal) -> None:
    body = json.dumps({"detail": refusal.detail}, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    await send({"type": "http.response.start", "status": refusal.status,
                "headers": [(b"content-type", b"application/json"),
                            (b"content-length", str(len(body)).encode("ascii"))]})
    await send({"type": "http.response.body", "body": body})


async def _refuse_host(send) -> None:
    body = json.dumps({"refused": HOST_REFUSAL, "detail": HOST_REFUSED}, separators=(",", ":")).encode("utf-8")
    await send({"type": "http.response.start", "status": 403,
                "headers": [(b"content-type", b"application/json"),
                            (b"content-length", str(len(body)).encode("ascii"))]})
    await send({"type": "http.response.body", "body": body})


class HostGate:
    """The Host rule's gate for the console (W16 part 4d), in both modes: pure ASGI, outside the proxy-mode gate,
    the session and every route, inside the security headers, so its refusal carries them. `lifespan` passes
    through; an `http` request the rule refuses is answered 403 `{"refused": "host_not_allowed", "detail": ...}`
    and runs nothing; a `websocket` it refuses is closed before it is accepted; any other scope type is refused by
    raising. /health and /healthz are no exception: a container's healthcheck asks by the instance's own name."""

    def __init__(self, app, config: IdentityConfig):
        self.app = app
        self.config = config

    async def __call__(self, scope, receive, send):
        kind = scope.get("type")
        if kind == "lifespan":
            await self.app(scope, receive, send)
            return
        if kind not in ("http", "websocket"):
            raise RuntimeError(f"HostGate refuses an ASGI scope type it does not know: {kind!r}")
        if host_refused(self.config, scope):
            if kind == "websocket":
                await send({"type": "websocket.close", "code": WEBSOCKET_REFUSED})
            else:
                await _refuse_host(send)
            return
        await self.app(scope, receive, send)


class IdentityGate:
    """The proxy-mode gate: pure ASGI, not `BaseHTTPMiddleware`, because
    `/chat` streams. `lifespan` passes through; an `http` request is decided
    (`decide`) unless its path is exactly /health or /healthz; a refusal is
    answered as JSON `{"detail": ...}`; a `websocket` is refused before it is
    accepted; any other scope type is refused by raising. The only identity
    on a scope below the gate is the gate's own verdict: a key an outer
    layer planted is overwritten or removed."""

    def __init__(self, app, config: IdentityConfig):
        self.app = app
        self.config = config

    async def __call__(self, scope, receive, send):
        kind = scope.get("type")
        if kind == "lifespan":
            await self.app(scope, receive, send)
            return
        if kind == "websocket":
            await send({"type": "websocket.close", "code": WEBSOCKET_REFUSED})
            return
        if kind != "http":
            raise RuntimeError(f"IdentityGate refuses an ASGI scope type it does not know: {kind!r}")
        scope.pop(SCOPE_KEY, None)
        if scope.get("path") in OPEN_PATHS:
            await self.app(scope, receive, send)
            return
        verdict = decide(self.config, scope)
        if isinstance(verdict, Refusal):
            await _refuse(send, verdict)
            return
        scope[SCOPE_KEY] = verdict
        await self.app(scope, receive, send)


__all__ = ["AuthConfigError", "BadAllowedHosts", "BadIdentityHeader", "CROSS_SITE", "DEFAULT_HEADER",
           "EXIT_AUTH_CONFIG", "EstablishedIdentity", "HEADER_SETTING", "HOSTS_SETTING", "HOST_REFUSAL",
           "HOST_REFUSED", "HostGate", "IdentityConfig", "IdentityGate", "KNOWN_MODES", "OWN_NAMES",
           "allowed_hosts", "allowed_hosts_reason", "host_refused",
           "MODE_SETTING", "NOTES", "NO_ESTABLISHED", "NO_IDENTITY", "NOT_LOOPBACK", "NOT_OWNER", "OPEN_PATHS",
           "OWNER_NOT_SET", "OWNER_SETTING", "OwnerWithoutProxy", "owner_reason", "AuthModeNotAllowed",
           "REQUIRED_SETTING", "required_mode_reason", "PROXY", "REWRITTEN", "Refusal", "RequestHeaders", "SAFE_METHODS",
           "SCOPE_KEY", "TOKEN", "UnknownAuthMode", "auth_config_reason", "auth_mode_name", "decide",
           "identity_config", "identity_on_scope", "is_cross_site", "is_local_console_client",
           "is_loopback_address", "is_loopback_peer", "read_request_headers", "RELAYED_HEADERS", "RELAYED_PREFIX"]
