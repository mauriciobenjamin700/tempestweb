"""Egress guard for WebPush endpoints: judge the URL, then pin the connection.

A push endpoint is a URL the *subscriber* chose, so the request the server makes
to it is egress to an untrusted destination. This module holds the mechanics;
:mod:`tempestweb.server.webpush` decides when to apply them and which exception a
refusal becomes.

Two moments, because a name can start pointing somewhere else in between:

- :func:`endpoint_host` and :func:`is_internal_host` judge the URL text alone. No
  lookup, so a host app may call them from an ``async`` route.
- :func:`public_addresses` resolves the name right before a send, and
  :func:`guarded_session` makes the request go to **those** addresses. Resolving
  and then letting the HTTP client resolve again would leave a window for the
  answer to change.
"""

from __future__ import annotations

import ipaddress
import re
import socket
from collections.abc import Sequence
from typing import TYPE_CHECKING, Any, Final
from urllib.parse import urlsplit, urlunsplit

if TYPE_CHECKING:
    import requests
    from urllib3 import ProxyManager

#: Characters a serialized endpoint never holds: browsers emit printable ASCII
#: with everything else percent-encoded, and backslash is where URL parsers
#: disagree about the host.
_FOREIGN_CHARACTER: Final[re.Pattern[str]] = re.compile(r"[^\x21-\x7e]|\\")

#: The shape of a DNS name as it appears in a serialized (punycode) URL.
_DNS_NAME: Final[re.Pattern[str]] = re.compile(r"[a-z0-9._-]+")

#: RFC 6052 NAT64 prefix: the low 32 bits are the IPv4 the gateway reaches.
#: Ported from tempest-common's ``NAT64_WELL_KNOWN_PREFIX``.
_NAT64_PREFIX: Final[ipaddress.IPv6Network] = ipaddress.IPv6Network("64:ff9b::/96")

#: The only block IANA allocates global unicast IPv6 from. :mod:`ipaddress` calls
#: everything it has no entry for global, which includes deprecated forms that
#: carry an IPv4 address (IPv4-compatible, IPv4-translated) and site-local.
_IPV6_GLOBAL_UNICAST: Final[ipaddress.IPv6Network] = ipaddress.IPv6Network("2000::/3")

#: Deprecated 6to4 block, inside the one above: it carries an IPv4 address too,
#: and :mod:`ipaddress` reports it as global on the older 3.11 and 3.12 patches.
_IPV6_6TO4: Final[ipaddress.IPv6Network] = ipaddress.IPv6Network("2002::/16")


def is_public_address(address: str) -> bool:
    """Say whether an address is a globally routable unicast IP.

    Refuses loopback, private, link-local, shared (CGNAT), reserved, unspecified
    and multicast addresses. An IPv6 form that carries an IPv4 address is judged
    by the IPv4 it reaches: IPv4-mapped (``::ffff:0:0/96``) and the NAT64
    well-known prefix. Any other IPv6 has to be global unicast. Follows
    tempest-common's ``is_public_address``, which this package cannot depend on:
    it requires Python 3.12, this one runs on 3.11.

    Args:
        address: The textual IP address (an IPv6 zone id is ignored).

    Returns:
        Whether a push may be sent to it.

    Raises:
        ValueError: If ``address`` is not an IP address.
    """
    ip = ipaddress.ip_address(address.split("%", 1)[0])
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped is not None:
            ip = ip.ipv4_mapped
        elif ip in _NAT64_PREFIX:
            ip = ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)
        elif ip not in _IPV6_GLOBAL_UNICAST or ip in _IPV6_6TO4:
            return False
    return ip.is_global and not ip.is_multicast


def _literal_address(host: str) -> str | None:
    """Read a host as the IP address it spells, if it spells one.

    Besides the dotted quad and IPv6, ``getaddrinfo`` accepts the older numeric
    IPv4 spellings (one number, octal or hexadecimal parts, fewer than four
    parts) and a trailing dot. :mod:`ipaddress` rejects all of them, so they go
    through ``inet_aton``, which reads them the way the resolver would.

    Args:
        host: The URL host, an IPv6 literal without its brackets.

    Returns:
        The canonical address, or None when the host is a name.
    """
    host = host.rstrip(".")
    try:
        return str(ipaddress.ip_address(host.split("%", 1)[0]))
    except ValueError:
        pass
    try:
        return socket.inet_ntoa(socket.inet_aton(host))
    except OSError:
        return None


def endpoint_host(endpoint: str) -> str:
    """Check the shape of an endpoint URL and return its host.

    Args:
        endpoint: The push endpoint URL.

    Returns:
        The lower-cased host, an IPv6 literal without its brackets.

    Raises:
        ValueError: Saying what is wrong, when the endpoint is not an ``https``
            URL naming a host and nothing in front of it. The message never
            repeats the URL: an endpoint is a capability, and it may carry a
            password.
    """
    if _FOREIGN_CHARACTER.search(endpoint):
        raise ValueError("it holds characters a URL does not")
    try:
        parts = urlsplit(endpoint)
        host, port = parts.hostname, parts.port
    except ValueError as exc:
        raise ValueError("it is not a valid URL") from exc
    if parts.scheme != "https":
        raise ValueError("it is not an https:// URL")
    if "@" in parts.netloc:
        raise ValueError("it carries credentials")
    if not host or port == 0:
        raise ValueError("it does not name a host and port")
    if not _DNS_NAME.fullmatch(host) and _literal_address(host) is None:
        raise ValueError("its host is not a DNS name or an IP address")
    return host


def is_internal_host(host: str) -> bool:
    """Say whether a host is internal by its spelling, before any lookup.

    A name that merely *resolves* to an internal address is not caught here, and
    cannot be: only :func:`public_addresses`, at send time, can tell.

    Args:
        host: The host returned by :func:`endpoint_host`.

    Returns:
        Whether the host is ``localhost`` (or a name under it) or spells an IP
        address that is not public.
    """
    literal = _literal_address(host)
    if literal is not None:
        return not is_public_address(literal)
    return f".{host.rstrip('.')}".endswith(".localhost")


def public_addresses(host: str) -> list[str]:
    """Resolve a host once and return where a push to it may connect.

    Args:
        host: The host returned by :func:`endpoint_host`.

    Returns:
        Every address of the answer, in the resolver's order, when **all** of
        them are public; [] otherwise, so one internal address refuses the name.

    Raises:
        OSError: If the name does not resolve. A name the resolver cannot even
            encode (an empty or oversized label) is reported the same way.
    """
    literal = _literal_address(host)
    if literal is not None:
        addresses = [literal]
    else:
        try:
            answer = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
        except UnicodeError as exc:
            raise OSError(f"invalid host name {host!r}") from exc
        addresses = [str(entry[4][0]) for entry in answer]
    return addresses if all(map(is_public_address, addresses)) else []


def _aimed_at(
    request: requests.PreparedRequest, address: str
) -> requests.PreparedRequest:
    """Copy a request, replacing the host it connects to by an address.

    Args:
        request: The prepared request, addressed to the host name.
        address: The address to connect to.

    Returns:
        The copy, whose ``Host`` header still carries the original host.
    """
    parts = urlsplit(str(request.url))
    literal = f"[{address}]" if ":" in address else address
    netloc = literal if parts.port is None else f"{literal}:{parts.port}"
    aimed = request.copy()
    aimed.headers["Host"] = parts.netloc
    aimed.url = urlunsplit(parts._replace(netloc=netloc))
    return aimed


def _never_connected(error: requests.ConnectionError) -> bool:
    """Say whether a request failed before any connection was open.

    Only then is it safe to try another address: once the connection exists the
    push service may already have accepted the message.

    Args:
        error: The failure ``requests`` raised.

    Returns:
        Whether opening the connection is what failed.
    """
    from urllib3.exceptions import ConnectTimeoutError, NewConnectionError

    reason = getattr(error.args[0], "reason", None) if error.args else None
    return isinstance(reason, (ConnectTimeoutError, NewConnectionError))


def guarded_session(host: str, addresses: Sequence[str]) -> requests.Session:
    """Build the ``requests`` session one push goes through.

    The session never follows a redirect: a push service answers the ``POST``
    itself, so a 3xx comes back as the response it is. Given ``addresses``, it
    connects to them and to nothing else, trying the next one when a connection
    cannot be opened (what ``urllib3`` does with a name's addresses). ``Host``,
    SNI and the certificate check keep ``host``, through a ``CONNECT`` proxy too.

    Args:
        host: The endpoint host, which TLS must answer for.
        addresses: The addresses from :func:`public_addresses`; empty leaves
            name resolution to ``requests``.

    Returns:
        The session, for the caller to close.

    Raises:
        ImportError: If ``requests`` is not installed (``pywebpush`` needs it).
    """
    import requests
    from requests.adapters import HTTPAdapter

    class _PinnedAdapter(HTTPAdapter):
        """Connects to the judged addresses while TLS answers for the host."""

        def init_poolmanager(
            self,
            connections: int,
            maxsize: int,
            block: bool = False,
            **pool_kwargs: Any,  # noqa: ANN401 - urllib3's own signature
        ) -> None:
            """Create the pool manager with the TLS name fixed to the host.

            Args:
                connections: Number of pools to cache.
                maxsize: Connections kept per pool.
                block: Whether an exhausted pool blocks.
                **pool_kwargs: Forwarded to ``urllib3``.
            """
            super().init_poolmanager(
                connections,
                maxsize,
                block,
                server_hostname=host,
                assert_hostname=host,
                **pool_kwargs,
            )

        def proxy_manager_for(
            self,
            proxy: str,
            **proxy_kwargs: Any,  # noqa: ANN401 - urllib3's own signature
        ) -> ProxyManager:
            """Create a proxy manager with the TLS name fixed to the host.

            Args:
                proxy: The proxy URL.
                **proxy_kwargs: Forwarded to ``urllib3``.

            Returns:
                The proxy manager.
            """
            manager: ProxyManager = super().proxy_manager_for(
                proxy, server_hostname=host, assert_hostname=host, **proxy_kwargs
            )
            return manager

        def send(
            self,
            request: requests.PreparedRequest,
            *args: Any,  # noqa: ANN401 - forwarded to HTTPAdapter.send
            **kwargs: Any,  # noqa: ANN401 - forwarded to HTTPAdapter.send
        ) -> requests.Response:
            """Send to the first judged address that accepts a connection.

            Args:
                request: The prepared request, addressed to the host name.
                *args: Forwarded to ``HTTPAdapter.send``.
                **kwargs: Forwarded to ``HTTPAdapter.send``.

            Returns:
                The response.

            Raises:
                requests.ConnectionError: When the request failed, or when no
                    address accepted a connection.
            """
            for address in addresses[:-1]:
                try:
                    return super().send(_aimed_at(request, address), *args, **kwargs)
                except requests.ConnectionError as exc:
                    if not _never_connected(exc):
                        raise
            return super().send(_aimed_at(request, addresses[-1]), *args, **kwargs)

    class _GuardedSession(requests.Session):
        """A session for which no response is a redirect."""

        def get_redirect_target(self, resp: requests.Response) -> None:
            """Report that there is nowhere to go next.

            Args:
                resp: The response just received.
            """

    session = _GuardedSession()
    if addresses:
        session.mount("https://", _PinnedAdapter())
    return session
