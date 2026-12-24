"""The WebPush egress guard: which endpoints are refused, and how a push dials.

A push endpoint is a URL the *subscriber* chose, so every request to one is
egress to an untrusted destination. These tests cover both halves of the guard in
``tempestweb.server.webpush``: the shape check on subscribe, and the resolve,
judge and pin on send.

**The network here is real up to the dial.** :class:`_Network` answers DNS and
rewrites the address a socket connects to, so a "public" address lands on a TLS
server listening on loopback. Everything between — ``pywebpush``, ``requests``,
``urllib3``, the TLS handshake, the certificate check — is the real thing, which
is what lets a test claim that a request was, or was not, sent.
"""

from __future__ import annotations

import contextlib
import datetime
import http.server
import ipaddress
import re
import socket
import ssl
import sys
import threading
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

from tempestweb.server._webpush_egress import is_public_address
from tempestweb.server.webpush import (
    InMemorySubscriptionStore,
    VapidConfig,
    WebPushEndpointRefusedError,
    WebPushService,
    generate_vapid_keys,
    webpush_router,
)

pytest.importorskip("pywebpush")

PUSH_HOST = "push.example.com"
PUBLIC = "93.184.216.34"
OTHER_PUBLIC = "93.184.216.35"

KEYS = generate_vapid_keys()
VAPID = VapidConfig(
    public_key=KEYS.public_key,
    private_key=KEYS.private_key,
    subject="mailto:dev@example.com",
)

#: Endpoints whose URL alone is enough to refuse them.
REFUSED_BY_URL = [
    pytest.param("http://push.example.com/e1", id="plain-http"),
    pytest.param("ftp://push.example.com/e1", id="other-scheme"),
    pytest.param("//push.example.com/e1", id="no-scheme"),
    pytest.param("https:///e1", id="no-host"),
    pytest.param("https://user:secret@push.example.com/e1", id="credentials"),
    pytest.param("https://push.example.com@10.0.0.1/e1", id="credentials-as-host"),
    pytest.param("https://@push.example.com/e1", id="empty-credentials"),
    pytest.param("https://push.example.com:99999/e1", id="port-out-of-range"),
    pytest.param("https://push.example.com/e 1", id="whitespace"),
    pytest.param("https://push.example.com\n.evil.test/e1", id="newline"),
    pytest.param("https://push.example.com\\.evil.test/e1", id="backslash"),
    pytest.param("https://[::1/e1", id="unbalanced-bracket"),
    pytest.param("https://\u2460\u2461\u2466.0.0.1/e1", id="non-ascii-digits"),
    pytest.param("https://localhost/e1", id="localhost"),
    pytest.param("https://LocalHost:8443/e1", id="localhost-mixed-case"),
    pytest.param("https://localhost./e1", id="localhost-rooted"),
    pytest.param("https://app.localhost/e1", id="localhost-subdomain"),
    pytest.param("https://127.0.0.1/e1", id="loopback"),
    pytest.param("https://127.0.0.1./e1", id="loopback-rooted"),
    pytest.param("https://10.1.2.3/e1", id="private-10"),
    pytest.param("https://172.16.0.9/e1", id="private-172"),
    pytest.param("https://192.168.0.10/e1", id="private-192"),
    pytest.param("https://169.254.169.254/latest", id="link-local"),
    pytest.param("https://100.64.0.1/e1", id="shared"),
    pytest.param("https://0.0.0.0/e1", id="unspecified"),
    pytest.param("https://224.0.0.1/e1", id="multicast"),
    pytest.param("https://2130706433/e1", id="decimal"),
    pytest.param("https://0177.0.0.1/e1", id="octal"),
    pytest.param("https://0x7f000001/e1", id="hexadecimal"),
    pytest.param("https://127.1/e1", id="short-form"),
    pytest.param("https://[::1]/e1", id="v6-loopback"),
    pytest.param("https://[::]/e1", id="v6-unspecified"),
    pytest.param("https://[::ffff:127.0.0.1]/e1", id="v4-mapped"),
    pytest.param("https://[::ffff:0:127.0.0.1]/e1", id="v4-translated"),
    pytest.param("https://[64:ff9b::a9fe:a9fe]/e1", id="nat64"),
    pytest.param("https://[fe80::1%25eth0]/e1", id="v6-link-local-zone"),
    pytest.param("https://[fd00::1]/e1", id="v6-unique-local"),
]


def _sub(endpoint: str) -> dict[str, Any]:
    """Build a subscription whose keys ``pywebpush`` can really encrypt for.

    Args:
        endpoint: The push endpoint URL.

    Returns:
        A browser-shaped subscription.
    """
    return {
        "endpoint": endpoint,
        "keys": {"p256dh": KEYS.public_key, "auth": "AAAAAAAAAAAAAAAAAAAAAA"},
    }


# ---------------------------------------------------------------------------
# A push service and a network to reach it over
# ---------------------------------------------------------------------------


@dataclass
class _PushServer:
    """What a local push service saw.

    Attributes:
        port: The loopback port it listens on.
        hits: ``(method, path, Host header)`` of every request received.
        server_names: The SNI name of every TLS handshake.
    """

    port: int
    hits: list[tuple[str, str, str]] = field(default_factory=list)
    server_names: list[str | None] = field(default_factory=list)


@dataclass
class _Certificate:
    """A self-signed certificate on disk.

    Attributes:
        certificate: PEM certificate path, which is also its own trust bundle.
        key: PEM private key path.
    """

    certificate: Path
    key: Path


@pytest.fixture(scope="module")
def certificate(tmp_path_factory: pytest.TempPathFactory) -> _Certificate:
    """Issue a certificate valid for the push host, localhost and loopback."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID

    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "tempestweb tests")])
    now = datetime.datetime.now(datetime.UTC)
    issued = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=1))
        .add_extension(
            x509.SubjectAlternativeName(
                [
                    x509.DNSName(PUSH_HOST),
                    x509.DNSName("localhost"),
                    x509.IPAddress(ipaddress.ip_address("127.0.0.1")),
                ]
            ),
            critical=False,
        )
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .sign(key, hashes.SHA256())
    )
    folder = tmp_path_factory.mktemp("webpush-tls")
    paths = _Certificate(folder / "cert.pem", folder / "key.pem")
    paths.certificate.write_bytes(issued.public_bytes(serialization.Encoding.PEM))
    paths.key.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    return paths


@contextlib.contextmanager
def _push_server(
    certificate: _Certificate | None,
    *,
    status: int = 201,
    location: str | None = None,
) -> Iterator[_PushServer]:
    """Run a push service on loopback for the duration of the block.

    Args:
        certificate: The certificate to serve TLS with, or None for plain HTTP.
        status: The status every request is answered with.
        location: A ``Location`` header to answer with, for redirects.

    Yields:
        The record of what the service received.
    """

    class Handler(http.server.BaseHTTPRequestHandler):
        """Record the request and answer the configured status."""

        def _answer(self) -> None:
            length = int(self.headers.get("Content-Length") or 0)
            self.rfile.read(length)
            seen.hits.append((self.command, self.path, self.headers["Host"]))
            self.send_response(status)
            if location is not None:
                self.send_header("Location", location)
            self.send_header("Content-Length", "0")
            self.end_headers()

        do_GET = _answer  # noqa: N815 - the name http.server looks up
        do_POST = _answer  # noqa: N815 - the name http.server looks up

        def log_message(self, format: str, *args: Any) -> None:
            """Keep the test output quiet."""

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    seen = _PushServer(port=server.server_address[1])
    if certificate is not None:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(certificate.certificate, certificate.key)
        context.sni_callback = lambda _sock, name, _ctx: seen.server_names.append(name)
        server.socket = context.wrap_socket(server.socket, server_side=True)
    server.handle_error = lambda *_args: None  # type: ignore[method-assign]
    thread = threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True)
    thread.start()
    try:
        yield seen
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


@dataclass
class _Network:
    """Controls name resolution and records every address dialled.

    Attributes:
        answers: What each host resolves to, one entry per lookup; the last one
            repeats, so a single entry is a stable answer. No entry at all means
            the name does not exist.
        lookups: Every name (not IP literal) that was resolved.
        dialled: Every address a socket connected to.
        refusing: Public addresses that refuse the connection.
    """

    answers: dict[str, list[list[str]]] = field(default_factory=dict)
    lookups: list[str] = field(default_factory=list)
    dialled: list[str] = field(default_factory=list)
    refusing: set[str] = field(default_factory=set)

    def resolves(self, host: str, *answers: list[str]) -> None:
        """Set the answers a host gives, one per lookup.

        Args:
            host: The hostname.
            *answers: The addresses of each successive lookup.
        """
        self.answers[host] = list(answers)


@pytest.fixture
def network(monkeypatch: pytest.MonkeyPatch, certificate: _Certificate) -> _Network:
    """Install the controlled network, trusting the test certificate."""
    net = _Network()
    real_getaddrinfo = socket.getaddrinfo
    real_connect = socket.socket.connect

    def getaddrinfo(host: Any, port: Any, *args: Any, **kwargs: Any) -> Any:
        if host not in net.answers:
            return real_getaddrinfo(host, port, *args, **kwargs)
        net.lookups.append(host)
        queue = net.answers[host]
        if not queue:
            raise socket.gaierror(socket.EAI_NONAME, "Name or service not known")
        addresses = queue.pop(0) if len(queue) > 1 else queue[0]
        return [
            entry
            for address in addresses
            for entry in real_getaddrinfo(address, port, *args, **kwargs)
        ]

    def connect(self: socket.socket, address: Any) -> None:
        host = address[0]
        net.dialled.append(host)
        if host in net.refusing:
            raise ConnectionRefusedError(111, "Connection refused")
        if host in {PUBLIC, OTHER_PUBLIC}:
            address = ("127.0.0.1", *address[1:])
        real_connect(self, address)

    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setenv("REQUESTS_CA_BUNDLE", str(certificate.certificate))
    for name in ("HTTPS_PROXY", "https_proxy", "ALL_PROXY", "all_proxy"):
        monkeypatch.delenv(name, raising=False)
    return net


# ---------------------------------------------------------------------------
# Subscribe: refused by the URL alone
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("endpoint", REFUSED_BY_URL)
def test_subscribing_a_refused_endpoint_answers_400_and_stores_nothing(
    endpoint: str,
) -> None:
    """The route answers a 4xx the client can read, never a 500."""
    fastapi = pytest.importorskip("fastapi")
    testclient = pytest.importorskip("fastapi.testclient")

    service = WebPushService(VAPID)
    app = fastapi.FastAPI()
    app.include_router(webpush_router(service))
    client = testclient.TestClient(app, raise_server_exceptions=False)

    response = client.post("/webpush/subscribe", json=_sub(endpoint))

    assert response.status_code == 400
    assert "endpoint" in response.json()["detail"]
    assert service.store.all() == []


@pytest.mark.parametrize("endpoint", [None, 7, ["https://push.example.com/e1"], {}])
def test_subscribing_an_endpoint_that_is_not_text_answers_400(endpoint: Any) -> None:
    """An endpoint of the wrong JSON type is the caller's mistake too."""
    fastapi = pytest.importorskip("fastapi")
    testclient = pytest.importorskip("fastapi.testclient")

    service = WebPushService(VAPID)
    app = fastapi.FastAPI()
    app.include_router(webpush_router(service))
    client = testclient.TestClient(app, raise_server_exceptions=False)

    response = client.post("/webpush/subscribe", json={"endpoint": endpoint})

    assert response.status_code == 400
    assert service.store.all() == []


@pytest.mark.parametrize(
    "endpoint",
    [
        "https://fcm.googleapis.com/fcm/send/abc:APA91b-_x",
        "https://updates.push.services.mozilla.com/wpush/v2/gAAAA==",
        "https://web.push.apple.com/QGuQyavXut",
        "https://wns2-by3p.notify.windows.com/w/?token=BQYA%2bA%3d%3d",
        "https://push.example.com:8443/e1",
        f"https://{PUBLIC}/e1",
    ],
)
def test_subscribing_a_public_endpoint_is_accepted_without_a_lookup(
    endpoint: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Subscribe never resolves: a host app calls it from an async route."""

    def no_dns(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("add_subscription must not touch DNS")

    monkeypatch.setattr(socket, "getaddrinfo", no_dns)
    service = WebPushService(VAPID)
    service.add_subscription("u1", _sub(endpoint))
    assert service.store.list_for("u1") == [_sub(endpoint)]


# ---------------------------------------------------------------------------
# Send: rows already in the store are judged again
# ---------------------------------------------------------------------------


def test_a_stored_plain_http_loopback_endpoint_receives_nothing() -> None:
    """A row saved before the guard existed is refused, and no request leaves."""
    with _push_server(None) as internal:
        store = InMemorySubscriptionStore()
        store.add("u1", _sub(f"http://127.0.0.1:{internal.port}/e1"))
        outcomes = WebPushService(VAPID, store=store).send_to_owner("u1", {"t": 1})

    assert internal.hits == []
    assert outcomes[0].ok is False
    assert outcomes[0].status_code is None
    assert "https" in (outcomes[0].error or "")


@pytest.mark.parametrize("host", ["127.0.0.1", "localhost", "2130706433", "127.1"])
def test_a_stored_https_loopback_endpoint_receives_nothing(
    host: str, network: _Network, certificate: _Certificate
) -> None:
    """HTTPS on its own is not enough: the destination has to be public."""
    with _push_server(certificate) as internal:
        store = InMemorySubscriptionStore()
        store.add("u1", _sub(f"https://{host}:{internal.port}/e1"))
        outcomes = WebPushService(VAPID, store=store).send_to_owner("u1", {"t": 1})

    assert internal.hits == []
    assert network.dialled == []
    assert outcomes[0].ok is False


@pytest.mark.parametrize("endpoint", REFUSED_BY_URL)
def test_an_injected_sender_is_never_handed_a_refused_endpoint(endpoint: str) -> None:
    """The check belongs to the service, so a custom sender gets it for free."""
    calls: list[dict[str, Any]] = []
    store = InMemorySubscriptionStore()
    store.add("u1", _sub(endpoint))
    service = WebPushService(
        VAPID, store=store, sender=lambda **kwargs: calls.append(kwargs)
    )

    outcome = service.broadcast({"title": "x"})[0]

    assert calls == []
    assert outcome.ok is False
    assert outcome.gone is False
    assert outcome.error
    assert "secret" not in outcome.error, "credentials never reach the message"
    assert len(store.all()) == 1, "refusing is not pruning"


def test_a_host_that_moved_inside_after_subscribing_is_refused_on_send(
    network: _Network, certificate: _Certificate
) -> None:
    """The DNS answer is judged at send time, not remembered from subscribe."""
    with _push_server(certificate) as internal:
        network.resolves(PUSH_HOST, [PUBLIC])
        service = WebPushService(VAPID)
        service.add_subscription("u1", _sub(f"https://{PUSH_HOST}:{internal.port}/e1"))
        network.resolves(PUSH_HOST, ["127.0.0.1"])

        outcome = service.send_to_owner("u1", {"title": "x"})[0]

    assert internal.hits == []
    assert network.dialled == []
    assert outcome.ok is False
    assert "non-public" in (outcome.error or "")


@pytest.mark.parametrize("answer", [[PUBLIC, "10.0.0.5"], ["::1"], ["fd00::1"], []])
def test_every_address_of_the_answer_has_to_be_public(
    answer: list[str], network: _Network
) -> None:
    """One internal address in the answer refuses the whole name."""
    network.resolves(PUSH_HOST, answer)
    outcome = WebPushService(VAPID).send(_sub(f"https://{PUSH_HOST}/e1"), {"t": 1})
    assert outcome.ok is False
    assert network.dialled == []


def test_refused_and_unresolvable_rows_do_not_stop_the_batch(
    network: _Network, certificate: _Certificate
) -> None:
    """Bad rows come first in the store; the live one still gets its push."""
    network.resolves("moved.example.com", ["10.0.0.5"])
    network.resolves("nowhere.example.com")
    with _push_server(certificate) as service_side:
        network.resolves(PUSH_HOST, [PUBLIC])
        store = InMemorySubscriptionStore()
        store.add("u1", _sub("http://127.0.0.1/e1"))
        store.add("u1", _sub("https://moved.example.com/e2"))
        store.add("u1", _sub("https://nowhere.example.com/e3"))
        store.add("u1", _sub("https://a..b.example.com/e4"))
        store.add("u1", _sub(f"https://{PUSH_HOST}:{service_side.port}/live"))
        outcomes = WebPushService(VAPID, store=store).broadcast({"title": "x"})

    assert [outcome.ok for outcome in outcomes] == [False, False, False, False, True]
    assert "resolve" in (outcomes[2].error or "")
    assert "resolve" in (outcomes[3].error or "")
    assert [hit[1] for hit in service_side.hits] == ["/live"]


# ---------------------------------------------------------------------------
# Send: the request goes to the address that was judged, and nowhere else
# ---------------------------------------------------------------------------


def test_the_push_dials_the_judged_address_and_keeps_the_name(
    network: _Network, certificate: _Certificate
) -> None:
    """One lookup decides; ``Host``, SNI and the certificate keep the name.

    The second answer is internal. A sender that resolves again on its own would
    dial it, so the single lookup and the dialled address are the assertion.
    """
    network.resolves(PUSH_HOST, [PUBLIC], ["127.0.0.1"])
    with _push_server(certificate) as push:
        outcome = WebPushService(VAPID).send(
            _sub(f"https://{PUSH_HOST}:{push.port}/e1?token=a%2Fb"), {"title": "x"}
        )

    assert (outcome.ok, outcome.status_code, outcome.error) == (True, 201, None)
    assert network.lookups == [PUSH_HOST]
    assert network.dialled == [PUBLIC]
    assert push.hits == [("POST", "/e1?token=a%2Fb", f"{PUSH_HOST}:{push.port}")]
    assert push.server_names == [PUSH_HOST]


def test_the_certificate_is_still_checked_against_the_name(
    network: _Network, certificate: _Certificate
) -> None:
    """Dialling an address must not loosen TLS: the wrong name is refused."""
    network.resolves("other.example.com", [PUBLIC])
    with _push_server(certificate) as push:
        outcome = WebPushService(VAPID).send(
            _sub(f"https://other.example.com:{push.port}/e1"), {"title": "x"}
        )

    assert outcome.ok is False
    assert push.hits == []


def test_an_unreachable_address_falls_back_to_the_next_judged_one(
    network: _Network, certificate: _Certificate
) -> None:
    """A dead first address (broken IPv6, usually) does not lose the push."""
    network.resolves(PUSH_HOST, [OTHER_PUBLIC, PUBLIC])
    network.refusing.add(OTHER_PUBLIC)
    with _push_server(certificate) as push:
        outcome = WebPushService(VAPID).send(
            _sub(f"https://{PUSH_HOST}:{push.port}/e1"), {"title": "x"}
        )

    assert outcome.ok is True
    assert network.dialled == [OTHER_PUBLIC, PUBLIC]
    assert len(push.hits) == 1


@pytest.mark.parametrize("status", [301, 302, 303, 307, 308])
def test_a_redirect_is_reported_and_never_followed(
    status: int, network: _Network, certificate: _Certificate
) -> None:
    """A push service answers the POST itself, so a 3xx is a failed delivery."""
    network.resolves(PUSH_HOST, [PUBLIC])
    with (
        _push_server(None) as internal,
        _push_server(
            certificate,
            status=status,
            location=f"http://127.0.0.1:{internal.port}/internal",
        ) as push,
    ):
        outcome = WebPushService(VAPID).send(
            _sub(f"https://{PUSH_HOST}:{push.port}/e1"), {"title": "x"}
        )

    assert internal.hits == []
    assert len(push.hits) == 1
    assert (outcome.ok, outcome.status_code) == (False, status)


def test_a_wrapper_around_pywebpush_gets_the_same_guard(
    network: _Network, certificate: _Certificate
) -> None:
    """The usual reason to inject a sender is an option such as ``ttl``.

    ``lambda **kwargs: pywebpush.webpush(ttl=60, **kwargs)`` forwards the guarded
    session, so it neither follows a redirect nor resolves the name again.
    """
    import pywebpush

    network.resolves(PUSH_HOST, [PUBLIC], ["127.0.0.1"])
    with (
        _push_server(None) as internal,
        _push_server(
            certificate,
            status=307,
            location=f"http://127.0.0.1:{internal.port}/internal",
        ) as push,
    ):
        service = WebPushService(
            VAPID, sender=lambda **kwargs: pywebpush.webpush(ttl=60, **kwargs)
        )
        outcome = service.send(
            _sub(f"https://{PUSH_HOST}:{push.port}/e1"), {"title": "x"}
        )

    assert outcome.ok is False
    assert internal.hits == []
    assert network.dialled == [PUBLIC]


def test_a_sender_with_a_closed_signature_still_works(network: _Network) -> None:
    """A sender that names its parameters is not handed one it does not know."""
    network.resolves(PUSH_HOST, [PUBLIC])
    seen: list[str] = []

    def sender(
        subscription_info: dict[str, Any],
        data: str,
        vapid_private_key: str,
        vapid_claims: dict[str, str],
        timeout: float,
    ) -> None:
        seen.append(subscription_info["endpoint"])

    outcome = WebPushService(VAPID, sender=sender).send(
        _sub(f"https://{PUSH_HOST}/e1"), {"title": "x"}
    )

    assert (outcome.ok, outcome.error) == (True, None)
    assert seen == [f"https://{PUSH_HOST}/e1"]


def test_a_sender_that_needs_no_requests_runs_without_it(
    network: _Network, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``requests`` arrives with ``pywebpush``; a custom sender may need neither."""
    network.resolves(PUSH_HOST, [PUBLIC])
    monkeypatch.setitem(sys.modules, "requests", None)
    seen: list[dict[str, Any]] = []

    outcome = WebPushService(VAPID, sender=lambda **kwargs: seen.append(kwargs)).send(
        _sub(f"https://{PUSH_HOST}/e1"), {"title": "x"}
    )

    assert (outcome.ok, outcome.error) == (True, None)
    assert "requests_session" not in seen[0]


def test_a_push_through_a_proxy_tunnels_to_the_judged_address(
    network: _Network, certificate: _Certificate, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Behind ``HTTPS_PROXY`` the tunnel is opened to the address, not the name.

    Left to the proxy, the name would be resolved a second time by somebody else.
    TLS inside the tunnel still answers for the name.
    """
    network.resolves(PUSH_HOST, [PUBLIC])
    with _push_server(certificate) as push, _connect_proxy(push.port) as tunnels:
        monkeypatch.setenv("HTTPS_PROXY", f"http://127.0.0.1:{tunnels.port}")
        outcome = WebPushService(VAPID).send(
            _sub(f"https://{PUSH_HOST}:{push.port}/e1"), {"title": "x"}
        )

    assert (outcome.ok, outcome.error) == (True, None)
    assert tunnels.targets == [f"{PUBLIC}:{push.port}"]
    assert push.server_names == [PUSH_HOST]


@dataclass
class _Tunnels:
    """What a local ``CONNECT`` proxy was asked for.

    Attributes:
        port: The loopback port it listens on.
        targets: The ``host:port`` of every ``CONNECT``.
    """

    port: int
    targets: list[str] = field(default_factory=list)


@contextlib.contextmanager
def _connect_proxy(upstream_port: int) -> Iterator[_Tunnels]:
    """Run a one-connection ``CONNECT`` proxy that always lands on loopback.

    Args:
        upstream_port: The loopback port every tunnel is joined to.

    Yields:
        The record of the tunnels requested.
    """
    listener = socket.create_server(("127.0.0.1", 0))
    seen = _Tunnels(port=listener.getsockname()[1])

    def pump(source: socket.socket, sink: socket.socket) -> None:
        with contextlib.suppress(OSError):
            while chunk := source.recv(65536):
                sink.sendall(chunk)
        with contextlib.suppress(OSError):
            sink.shutdown(socket.SHUT_WR)

    def serve() -> None:
        with contextlib.suppress(OSError):
            client, _ = listener.accept()
            with client:
                head = b""
                while b"\r\n\r\n" not in head:
                    head += client.recv(4096)
                target = re.match(rb"CONNECT (\S+) ", head)
                seen.targets.append(target.group(1).decode() if target else "")
                with socket.create_connection(("127.0.0.1", upstream_port)) as up:
                    client.sendall(b"HTTP/1.1 200 OK\r\n\r\n")
                    back = threading.Thread(target=pump, args=(up, client))
                    back.start()
                    pump(client, up)
                    back.join()

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    try:
        yield seen
    finally:
        listener.close()
        thread.join(timeout=5)


# ---------------------------------------------------------------------------
# The explicit way out, for a push service on a private network
# ---------------------------------------------------------------------------


def test_allow_private_networks_is_off_by_default() -> None:
    """The way out has to be asked for."""
    assert WebPushService(VAPID).allow_private_networks is False


def test_allow_private_networks_reaches_an_internal_push_service(
    network: _Network, certificate: _Certificate
) -> None:
    """The opt-out covers subscribe and send against a real internal service."""
    with _push_server(certificate) as internal:
        service = WebPushService(VAPID, allow_private_networks=True)
        service.add_subscription("u1", _sub(f"https://localhost:{internal.port}/e1"))
        outcome = service.send_to_owner("u1", {"title": "x"})[0]

    assert (outcome.ok, outcome.status_code, outcome.error) == (True, 201, None)
    assert len(internal.hits) == 1


def test_allow_private_networks_still_refuses_redirects(
    network: _Network, certificate: _Certificate
) -> None:
    """Trusting the subscribed host says nothing about where it points next."""
    with (
        _push_server(None) as elsewhere,
        _push_server(
            certificate,
            status=307,
            location=f"http://127.0.0.1:{elsewhere.port}/x",
        ) as internal,
    ):
        service = WebPushService(VAPID, allow_private_networks=True)
        outcome = service.send(
            _sub(f"https://localhost:{internal.port}/e1"), {"title": "x"}
        )

    assert outcome.status_code == 307
    assert elsewhere.hits == []


@pytest.mark.parametrize(
    "endpoint",
    ["http://127.0.0.1/e1", "https://user:secret@127.0.0.1/e1", "https:///e1"],
)
def test_allow_private_networks_keeps_the_url_rules(endpoint: str) -> None:
    """HTTPS, a host and no credentials are asked for in every configuration."""
    service = WebPushService(VAPID, allow_private_networks=True)
    with pytest.raises(WebPushEndpointRefusedError):
        service.add_subscription("u1", _sub(endpoint))


# ---------------------------------------------------------------------------
# What "public" means
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("address", "public"),
    [
        ("8.8.8.8", True),
        (PUBLIC, True),
        ("2607:f8b0:4006:80b::200e", True),
        ("::ffff:8.8.8.8", True),
        ("64:ff9b::808:808", True),
        ("127.0.0.1", False),
        ("10.0.0.1", False),
        ("100.64.0.1", False),
        ("169.254.169.254", False),
        ("0.0.0.0", False),
        ("224.0.0.1", False),
        ("240.0.0.1", False),
        ("255.255.255.255", False),
        ("::", False),
        ("::1", False),
        ("::127.0.0.1", False),
        ("::ffff:127.0.0.1", False),
        ("::ffff:0:127.0.0.1", False),
        ("64:ff9b::7f00:1", False),
        ("64:ff9b:1::7f00:1", False),
        ("2001:db8::1", False),
        ("2002:7f00:1::", False),
        ("4000::1", False),
        ("fc00::1", False),
        ("fe80::1%eth0", False),
        ("fec0::1", False),
        ("ff02::1", False),
    ],
)
def test_is_public_address(address: str, public: bool) -> None:
    """Only a globally routable unicast address is public, in any spelling."""
    assert is_public_address(address) is public
