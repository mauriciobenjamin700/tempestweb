"""Server-side WebPush: VAPID config, subscription store and sender (P3).

The **server owns the endpoint and the subscription store**; the browser client
(``client/push/web-push-client.js``) owns the subscribe flow and POSTs the raw
subscription here. This module mirrors the ``tempest-fastapi-sdk[webpush]``
patterns (pywebpush + VAPID), but keeps the heavy dependency lazy so importing
``tempestweb.server.webpush`` never requires ``pywebpush`` to be installed — the
dependency is only touched at first send.

VAPID keys / secrets are read from the environment and **never committed**. An
empty private key disables sending (dev-only), matching the framework's
"empty secret disables auth" convention.

Endpoints a host app wires (the framework does not dictate the schema):
    POST   /webpush/subscribe   -> WebPushService.add_subscription
    DELETE /webpush/my          -> WebPushService.remove_subscription

**Dead endpoints (HTTP 410 Gone and 404 Not Found) are pruned from the store on
send.** 410 is the push service reporting a cancelled subscription — measured
against FCM on 2026-08-27, right after an ``unsubscribe()`` in the browser. 404
is grouped with it because a push service answers 404 for a subscription it no
longer knows, and keeping such a row makes every later send retry an endpoint
that can never be delivered to again. The known risk of the grouping: a proxy or
a rewrite in front of the endpoint answering **its own** 404 (wrong path, not a
dead subscription) makes the prune drop a live subscriber, who then has to
subscribe again. The trade is deliberate — a stale row costs every send forever,
a re-subscribe costs one prompt — and it is pinned by test, not left to
accident.

A **403 is not a dead endpoint** (it is the push service refusing the VAPID
signature) and is never pruned: measured against FCM with a rotated key, the
subscription was still good.

Pruning by 410/404 is deliberately **not** scoped to an owner: the endpoint is
dead for everybody who holds it. Removal driven by a *request* is scoped — see
``webpush_router``'s ``/unsubscribe``.

**The subscriber chooses the endpoint, so it is treated as untrusted.**
:meth:`WebPushService.add_subscription` refuses a URL that is not ``https``,
carries credentials or spells an internal host; :meth:`WebPushService.send`
checks the same again (the row may predate the check, or come from a store
written elsewhere), resolves the name, refuses it unless every address is public,
and connects to those addresses without following redirects. The check belongs to
the service, so an injected sender is covered too. ``allow_private_networks`` is
the way out for a push service on an internal network.
"""

from __future__ import annotations

import base64
import inspect
import json
import os
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field
from typing import Any, Protocol

from tempestweb.server._webpush_egress import (
    endpoint_host,
    guarded_session,
    is_internal_host,
    public_addresses,
)

#: A subscription's primary key is its push endpoint URL (globally unique).
SubscriptionInfo = dict[str, Any]


def _b64url(raw: bytes) -> str:
    """Base64url-encode bytes without padding (the WebPush/VAPID convention)."""
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


@dataclass(slots=True)
class VapidKeys:
    """A freshly generated VAPID keypair (base64url, unpadded).

    Attributes:
        public_key: The application server key the browser subscribes with
            (65-byte uncompressed P-256 point).
        private_key: The signing key the server keeps secret (32-byte scalar).
    """

    public_key: str
    private_key: str


def generate_vapid_keys() -> VapidKeys:
    """Generate a P-256 VAPID keypair for WebPush.

    The public key is the browser ``applicationServerKey`` and the private key
    signs push requests server-side. Store the private key as a secret (env var)
    — never commit it.

    Returns:
        The base64url-encoded :class:`VapidKeys`.

    Raises:
        RuntimeError: If ``cryptography`` is not installed.
    """
    try:
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import ec
    except ImportError as exc:  # pragma: no cover - exercised via the error path
        raise RuntimeError(
            "cryptography is required to generate VAPID keys; install "
            'tempest-fastapi-sdk[webpush] or "cryptography".'
        ) from exc
    private = ec.generate_private_key(ec.SECP256R1())
    public_point = private.public_key().public_bytes(
        serialization.Encoding.X962,
        serialization.PublicFormat.UncompressedPoint,
    )
    private_scalar = private.private_numbers().private_value.to_bytes(32, "big")
    return VapidKeys(
        public_key=_b64url(public_point),
        private_key=_b64url(private_scalar),
    )


@dataclass(slots=True)
class VapidConfig:
    """VAPID credentials and contact for signing WebPush requests.

    Attributes:
        public_key: Base64url VAPID public key (shared with the browser client).
        private_key: Base64url VAPID private key (secret; empty disables sending).
        subject: VAPID ``sub`` claim — a ``mailto:`` or ``https:`` contact.
    """

    public_key: str = ""
    private_key: str = ""
    subject: str = "mailto:admin@example.com"

    @property
    def enabled(self) -> bool:
        """Whether sending is enabled (a private key is configured).

        Returns:
            True when a non-empty private key is present.
        """
        return bool(self.private_key)

    @classmethod
    def from_env(cls, prefix: str = "VAPID_") -> VapidConfig:
        """Build a config from environment variables.

        Reads ``<prefix>PUBLIC_KEY``, ``<prefix>PRIVATE_KEY`` and
        ``<prefix>SUBJECT``. Missing values fall back to the dataclass defaults.

        Args:
            prefix: Environment variable prefix.

        Returns:
            The populated config.
        """
        return cls(
            public_key=os.environ.get(f"{prefix}PUBLIC_KEY", ""),
            private_key=os.environ.get(f"{prefix}PRIVATE_KEY", ""),
            subject=os.environ.get(f"{prefix}SUBJECT", "mailto:admin@example.com"),
        )


class SubscriptionStore(Protocol):
    """Storage protocol for push subscriptions keyed by endpoint.

    A host app supplies a real implementation (SQLAlchemy, Redis, …); the default
    ``InMemorySubscriptionStore`` covers tests and single-process dev.
    """

    def add(self, owner: str, subscription: SubscriptionInfo) -> None:
        """Persist a subscription for an owner."""
        ...

    def remove(self, endpoint: str) -> bool:
        """Remove a subscription by endpoint. Returns whether one was removed."""
        ...

    def list_for(self, owner: str) -> list[SubscriptionInfo]:
        """Return all subscriptions for an owner ([] when none)."""
        ...

    def all(self) -> list[SubscriptionInfo]:
        """Return every stored subscription ([] when none)."""
        ...


@dataclass(slots=True)
class InMemorySubscriptionStore:
    """A simple in-memory subscription store (dev/tests).

    Subscriptions are keyed by their push ``endpoint`` so re-subscribing the same
    browser replaces, never duplicates. Each stored record carries its ``owner``.

    Attributes:
        _by_endpoint: Internal endpoint -> {owner, subscription} mapping.
    """

    _by_endpoint: dict[str, dict[str, Any]] = field(default_factory=dict)

    def add(self, owner: str, subscription: SubscriptionInfo) -> None:
        """Persist (or replace) a subscription for an owner.

        Args:
            owner: The owning user/topic identifier.
            subscription: The browser push subscription JSON (needs ``endpoint``).

        Raises:
            ValueError: If the subscription has no ``endpoint``.
        """
        endpoint = subscription.get("endpoint")
        if not endpoint:
            raise ValueError("subscription must include an endpoint")
        self._by_endpoint[endpoint] = {"owner": owner, "subscription": subscription}

    def remove(self, endpoint: str) -> bool:
        """Remove a subscription by endpoint.

        Args:
            endpoint: The push endpoint URL.

        Returns:
            True when a subscription was removed, False when absent.
        """
        return self._by_endpoint.pop(endpoint, None) is not None

    def list_for(self, owner: str) -> list[SubscriptionInfo]:
        """Return all subscriptions for an owner.

        Args:
            owner: The owning identifier.

        Returns:
            The subscriptions ([] when the owner has none).
        """
        return [
            rec["subscription"]
            for rec in self._by_endpoint.values()
            if rec["owner"] == owner
        ]

    def all(self) -> list[SubscriptionInfo]:
        """Return every stored subscription.

        Returns:
            All subscriptions ([] when empty).
        """
        return [rec["subscription"] for rec in self._by_endpoint.values()]


@dataclass(slots=True)
class SendOutcome:
    """The result of attempting to send to one subscription.

    Attributes:
        endpoint: The target push endpoint.
        ok: Whether the push was accepted.
        status_code: The push service HTTP status (when known), and ``None`` when
            it is not: a sender that returns no response object at all (an
            injected fake) or a ``str`` (``pywebpush.webpush(curl=True)``) leaves
            it unset rather than reporting a status nobody answered.
        gone: Whether the endpoint is dead (HTTP 410/404) and was pruned.
        error: A human-readable error when ``ok`` is False.
    """

    endpoint: str
    ok: bool
    status_code: int | None = None
    gone: bool = False
    error: str | None = None


#: A sender callable matching ``pywebpush.webpush``'s essential signature. It is
#: injected so tests can mock it; production resolves the real ``pywebpush.webpush``.
#: A sender that takes ``requests_session`` (by name or through ``**kwargs``) is
#: handed the guarded session, and should forward it.
WebPushSender = Callable[..., Any]


def _takes_session(sender: WebPushSender) -> bool:
    """Say whether a sender can be called with ``requests_session``.

    ``pywebpush.webpush`` and a ``**kwargs`` wrapper around it can. A sender that
    names every parameter and not this one would fail with a ``TypeError``, so it
    is called without it.

    Args:
        sender: The sender about to be called.

    Returns:
        Whether the keyword is accepted; False when the callable does not expose
        a signature.
    """
    try:
        parameters = inspect.signature(sender).parameters
    except (TypeError, ValueError):
        return False
    return "requests_session" in parameters or any(
        parameter.kind is inspect.Parameter.VAR_KEYWORD
        for parameter in parameters.values()
    )


def _status_of(response: Any) -> int | None:  # noqa: ANN401 - any sender's return
    """Read the push service HTTP status off whatever a sender handed back.

    There is no status to report unless the object carries one: an injected fake
    may return nothing, and ``pywebpush.webpush(curl=True)`` returns the request
    as a ``str``. Defaulting those to ``201`` (what this module used to do)
    fabricated a status the push service never answered, which contradicts
    :attr:`SendOutcome.status_code`'s own contract.

    Args:
        response: The sender's return value, or an exception's ``response``.

    Returns:
        The integer HTTP status, or None when the object exposes none.
    """
    status = getattr(response, "status_code", None)
    return status if isinstance(status, int) else None


def _default_sender() -> WebPushSender:
    """Resolve a sender over ``pywebpush``, translating its failures.

    ``pywebpush`` raises its own ``WebPushException``, carrying the push
    service's response; :class:`WebPushService` reads :class:`WebPushError` and
    its ``status_code``. Without the translation every real failure landed in the
    generic branch with ``status_code=None``, so **the 410-Gone pruning this
    module promises never ran in production** — only against the fake senders
    tests inject. Measured against FCM on 2026-08-27: an unsubscribed endpoint
    answers ``410 Gone`` and the dead subscription stayed in the store forever.

    Returns:
        A callable with ``pywebpush.webpush``'s signature that raises
        :class:`WebPushError` on failure.

    Raises:
        RuntimeError: If ``pywebpush`` is not installed.
    """
    try:
        from pywebpush import WebPushException
        from pywebpush import webpush as _webpush
    except ImportError as exc:  # pragma: no cover - exercised via mock in tests
        raise RuntimeError(
            "pywebpush is required to send WebPush; install "
            'tempest-fastapi-sdk[webpush] or "pywebpush".'
        ) from exc

    def send(**kwargs: Any) -> Any:  # noqa: ANN401 - pywebpush's own signature
        """Send one push, raising :class:`WebPushError` when it fails.

        Args:
            **kwargs (Any): Forwarded verbatim to ``pywebpush.webpush``.

        Returns:
            Whatever ``pywebpush.webpush`` returned (a ``requests`` response).

        Raises:
            WebPushError: When the push service rejected the message, carrying
                its HTTP status when the exception reports one.
        """
        try:
            return _webpush(**kwargs)
        except WebPushException as exc:
            status = _status_of(getattr(exc, "response", None))
            raise WebPushError(str(exc), status_code=status) from exc

    return send


class WebPushError(Exception):
    """Raised by a sender to signal a push delivery failure.

    Attributes:
        status_code: The push service HTTP status, when available.
    """

    def __init__(self, message: str, status_code: int | None = None) -> None:
        """Initialize the error.

        Args:
            message: The failure message.
            status_code: The push service HTTP status, when known.
        """
        super().__init__(message)
        self.status_code = status_code


class WebPushEndpointRefusedError(WebPushError, ValueError):
    """Raised when a push endpoint is not one the server will send to.

    A ``ValueError`` as well, like the store's answer to a subscription without
    an endpoint, so a route that turns that into a 4xx covers this one too.
    """


class WebPushService:
    """Owns the subscription store and sends VAPID-signed push messages.

    Args:
        vapid: The VAPID configuration.
        store: The subscription store (defaults to in-memory).
        sender: The push sender callable (defaults to ``pywebpush.webpush``,
            resolved lazily on first send; injected in tests).
        timeout: Per-send HTTP timeout in seconds, forwarded to the sender.
            ``pywebpush.webpush`` declares ``timeout: float | None = None`` and
            passes that ``None`` down to ``requests.post``, so its own
            ``kwargs.pop("timeout", 10000)`` fallback never applies and an
            unbounded send is the default — a push endpoint that accepts the TCP
            connection and then never answers hangs the caller forever. **10
            seconds** is the default here: FCM answered in ~1.0 s in the device
            measurement, so it leaves 10x headroom for a slow service while
            bounding the worst case to something a request can absorb.
        allow_private_networks: Accept endpoints on loopback, private and other
            non-public addresses, and skip the lookup that tells them apart. For
            a push service on an internal network, local development and tests
            with made-up hosts; **off by default**, and only for deployments
            where every subscriber is trusted. ``https``, no credentials in the
            URL and no redirects still apply.
    """

    def __init__(
        self,
        vapid: VapidConfig,
        store: SubscriptionStore | None = None,
        sender: WebPushSender | None = None,
        *,
        timeout: float = 10.0,
        allow_private_networks: bool = False,
    ) -> None:
        """Initialize the service."""
        self.vapid = vapid
        self.store: SubscriptionStore = store or InMemorySubscriptionStore()
        self.timeout = timeout
        self.allow_private_networks = allow_private_networks
        self._sender = sender

    def _check_endpoint(self, endpoint: object) -> str:
        """Refuse an endpoint its URL alone disqualifies, without any lookup.

        Args:
            endpoint: The subscription's ``endpoint``, whatever the client sent.

        Returns:
            The endpoint host.

        Raises:
            WebPushEndpointRefusedError: When there is no endpoint, it is not an
                ``https`` URL free of credentials, or (unless private networks
                are allowed) its host spells an internal destination.
        """
        if not isinstance(endpoint, str) or not endpoint:
            raise WebPushEndpointRefusedError("subscription must include an endpoint")
        try:
            host = endpoint_host(endpoint)
        except ValueError as exc:
            raise WebPushEndpointRefusedError(f"push endpoint refused: {exc}") from exc
        if not self.allow_private_networks and is_internal_host(host):
            raise WebPushEndpointRefusedError(
                "push endpoint refused: its host is a non-public address"
            )
        return host

    @contextmanager
    def _guarded_transport(
        self, endpoint: object, sender: WebPushSender
    ) -> Iterator[dict[str, Any]]:
        """Judge an endpoint and hold the session a push to it goes through.

        A sender that does not take ``requests_session`` gets the judgement only,
        and so does one running without ``requests`` installed: whatever it posts
        with, a ``requests`` session is of no use to it.

        Args:
            endpoint: The subscription's ``endpoint``.
            sender: The sender about to be called.

        Yields:
            The extra keyword arguments for the sender.

        Raises:
            WebPushEndpointRefusedError: When the endpoint is refused by its URL
                or by what its host resolves to.
            WebPushError: When the host does not resolve.
        """
        host = self._check_endpoint(endpoint)
        addresses: list[str] = []
        if not self.allow_private_networks:
            try:
                addresses = public_addresses(host)
            except OSError as exc:
                raise WebPushError(
                    f"push endpoint host {host!r} did not resolve"
                ) from exc
            if not addresses:
                raise WebPushEndpointRefusedError(
                    f"push endpoint refused: {host!r} resolves to a non-public address"
                )
        session = None
        if _takes_session(sender):
            with suppress(ImportError):
                session = guarded_session(host, addresses)
        if session is None:
            yield {}
            return
        with session:
            yield {"requests_session": session}

    def _prune_dead_endpoint(self, endpoint: str) -> bool:
        """Drop a dead endpoint from the store, never failing the send batch.

        This is the one place in this module where an exception is swallowed, and
        here that is the correct answer: the push service already said the
        endpoint is dead (410/404), and the fact the caller needs is already in
        :attr:`SendOutcome.gone` — whether the row actually went away changes
        nothing about *this* delivery.

        The store is host-supplied (SQLAlchemy, Redis), so its ``remove`` can
        raise on a dropped connection. Letting that propagate cancelled delivery
        to every **live** subscription queued behind the dead one in the same
        ``send_to_owner``/``broadcast`` batch, and answered ``POST
        {prefix}/send`` with a 500. Measured with a store raising on
        ``remove()`` and the dead endpoint first of two: the live endpoint was
        never even attempted.

        Args:
            endpoint: The push endpoint URL to remove.

        Returns:
            True when the store removed a subscription; False when it held none
            or the store itself failed.
        """
        try:
            return self.store.remove(endpoint)
        except Exception:  # noqa: BLE001 - a broken store must not stop delivery
            return False

    def _resolve_sender(self) -> WebPushSender:
        """Return the configured sender, resolving the default lazily.

        Returns:
            The sender callable.
        """
        if self._sender is None:
            self._sender = _default_sender()
        return self._sender

    def add_subscription(self, owner: str, subscription: SubscriptionInfo) -> None:
        """Persist a browser push subscription for an owner (POST /webpush/subscribe).

        Judges the endpoint URL without resolving its host, so an ``async`` route
        may call this inline. A public name that points inside is refused by
        :meth:`send`, the only moment the answer means anything.

        Args:
            owner: The owning user/topic identifier.
            subscription: The browser push subscription JSON.

        Raises:
            WebPushEndpointRefusedError: When the endpoint is missing, is not an
                ``https`` URL free of credentials, or names an internal host. It
                is a ``ValueError``.
        """
        self._check_endpoint(subscription.get("endpoint"))
        self.store.add(owner, subscription)

    def remove_subscription(self, endpoint: str) -> bool:
        """Remove a subscription by endpoint (DELETE /webpush/my).

        Args:
            endpoint: The push endpoint URL.

        Returns:
            Whether a subscription was removed.
        """
        return self.store.remove(endpoint)

    def send(
        self, subscription: SubscriptionInfo, payload: dict[str, Any]
    ) -> SendOutcome:
        """Send one VAPID-signed push to a single subscription.

        A dead endpoint (HTTP 410/404) is pruned from the store and reported with
        ``gone=True``; a store that fails while pruning is ignored, so one dead
        endpoint cannot cancel delivery to the live ones. Sending is a no-op
        success-free outcome when VAPID is disabled (no private key), so dev
        environments degrade cleanly.

        An endpoint that is refused, now or since it was stored, is reported as a
        failure with no ``status_code`` and **kept** in the store: no request was
        made, so nobody said it is dead, and a resolver that is briefly wrong
        must not cost the subscribers. A redirect is reported with its 3xx.

        The call **blocks** (``pywebpush`` posts with ``requests``) and is
        bounded by ``self.timeout``. An ``async`` caller must run it off the
        loop; ``webpush_router``'s ``/send`` route goes through
        ``run_in_threadpool`` for exactly that reason.

        Args:
            subscription: The target subscription JSON (needs ``endpoint``).
            payload: The JSON-able notification payload (title/body/data/...).

        Returns:
            The send outcome, carrying the status the push service answered (or
            None when the sender exposes no response).
        """
        endpoint = str(subscription.get("endpoint", ""))
        if not self.vapid.enabled:
            return SendOutcome(
                endpoint=endpoint, ok=False, error="VAPID disabled (no private key)"
            )

        sender = self._resolve_sender()
        try:
            with self._guarded_transport(
                subscription.get("endpoint"), sender
            ) as transport:
                response = sender(
                    subscription_info=subscription,
                    data=json.dumps(payload),
                    vapid_private_key=self.vapid.private_key,
                    vapid_claims={"sub": self.vapid.subject},
                    timeout=self.timeout,
                    **transport,
                )
        except WebPushError as exc:
            gone = exc.status_code in (404, 410)
            if gone:
                self._prune_dead_endpoint(endpoint)
            return SendOutcome(
                endpoint=endpoint,
                ok=False,
                status_code=exc.status_code,
                gone=gone,
                error=str(exc),
            )
        except Exception as exc:  # noqa: BLE001 - report any sender failure
            return SendOutcome(endpoint=endpoint, ok=False, error=str(exc))
        return SendOutcome(endpoint=endpoint, ok=True, status_code=_status_of(response))

    def send_to_owner(self, owner: str, payload: dict[str, Any]) -> list[SendOutcome]:
        """Send a push to every subscription an owner has.

        Returns [] when the owner has no subscriptions (never an error).

        Args:
            owner: The owning identifier.
            payload: The notification payload.

        Returns:
            One outcome per subscription ([] when the owner has none).
        """
        return [self.send(sub, payload) for sub in self.store.list_for(owner)]

    def broadcast(self, payload: dict[str, Any]) -> list[SendOutcome]:
        """Send a push to every stored subscription.

        Args:
            payload: The notification payload.

        Returns:
            One outcome per subscription ([] when the store is empty).
        """
        return [self.send(sub, payload) for sub in self.store.all()]


def webpush_router(
    service: WebPushService,
    *,
    owner: str = "default",
    prefix: str = "/webpush",
) -> Any:  # noqa: ANN401 - a FastAPI APIRouter (imported lazily)
    """Build a FastAPI router exposing the WebPush subscribe/send endpoints.

    Mount it on a host app with ``app.include_router(webpush_router(service))``.
    Endpoints (all JSON):

    - ``GET  {prefix}/vapid-public-key`` → ``{"public_key": ...}`` for the client
      to subscribe with.
    - ``POST {prefix}/subscribe`` (body: the browser subscription JSON) → stores
      it under ``owner``; a missing or refused ``endpoint`` answers 400.
    - ``POST {prefix}/unsubscribe`` (body: ``{"endpoint": ...}``) → removes it,
      **only when this ``owner`` holds it**; a body with no ``endpoint`` answers
      400, like ``/subscribe`` already did.
    - ``POST {prefix}/send`` (body: the notification payload) → pushes to every
      subscription of ``owner``; returns ``{"sent", "total"}``. The blocking
      send runs in a worker thread, so it never stalls the event loop.

    A single fixed ``owner`` keeps the default multi-tenant-free; an app with
    real users wires its own routes around the same :class:`WebPushService`,
    resolving the owner from auth.

    Args:
        service: The WebPush service (store + sender).
        owner: The owner every subscription is filed under (default ``"default"``).
        prefix: The route prefix.

    Returns:
        A configured ``fastapi.APIRouter``.

    Raises:
        RuntimeError: If FastAPI is not installed.
    """
    try:
        from fastapi import APIRouter, Body, HTTPException
        from starlette.concurrency import run_in_threadpool
    except ImportError as exc:  # pragma: no cover - server extra always ships it
        raise RuntimeError(
            "FastAPI is required for webpush_router; install "
            "tempest-fastapi-sdk or the server extra."
        ) from exc

    router = APIRouter(prefix=prefix, tags=["webpush"])

    @router.get("/vapid-public-key")
    async def vapid_public_key() -> dict[str, str]:
        """Return the VAPID public key the browser subscribes with."""
        return {"public_key": service.vapid.public_key}

    @router.post("/subscribe")
    async def subscribe(
        subscription: SubscriptionInfo = Body(...),  # noqa: B008 - FastAPI param
    ) -> dict[str, bool]:
        """Persist a browser push subscription under the router's owner.

        A body without an ``endpoint`` is the caller's mistake, so it answers
        **400** naming it. It used to reach the store's ``ValueError`` uncaught
        and come back as a 500 with a traceback — measured while wiring a probe
        that posted the wrong shape. An endpoint the service refuses is a
        ``ValueError`` as well, and answers the same 400 saying why.

        Raises:
            HTTPException: 400, when the body carries no push endpoint, or one
                the service refuses.
        """
        try:
            service.add_subscription(owner, subscription)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"ok": True}

    @router.post("/unsubscribe")
    async def unsubscribe(
        body: dict[str, Any] = Body(...),  # noqa: B008 - FastAPI param
    ) -> dict[str, bool]:
        """Remove one of **this owner's** subscriptions, by endpoint.

        The scope is the point. The store is keyed by endpoint alone, and the
        signature invites two routers over one service
        (``webpush_router(svc, owner="alice", prefix="/webpush/alice")`` and the
        same for ``"bob"``), so an unscoped remove let
        ``POST /webpush/alice/unsubscribe`` carrying **bob's** endpoint delete
        bob's subscription and answer ``{"removed": true}``. An endpoint this
        owner does not hold now answers ``{"removed": false}`` — the same answer
        as one already gone, so the route never reveals that somebody else holds
        it.

        Pruning a dead endpoint inside :meth:`WebPushService.send` stays
        unscoped, and that is correct: there the push service itself reported the
        endpoint dead, so it is dead for every owner.

        Raises:
            HTTPException: 400, when the body carries no push endpoint. It used
                to fall through to ``remove("")`` and answer
                ``{"removed": false}`` in silence, while ``/subscribe`` already
                answered 400 to the very same malformed body.
        """
        endpoint = str(body.get("endpoint") or "")
        if not endpoint:
            raise HTTPException(status_code=400, detail="body must include an endpoint")
        held = any(
            str(sub.get("endpoint", "")) == endpoint
            for sub in service.store.list_for(owner)
        )
        if not held:
            return {"removed": False}
        return {"removed": service.remove_subscription(endpoint)}

    @router.post("/send")
    async def send(
        payload: dict[str, Any] = Body(...),  # noqa: B008 - FastAPI param
    ) -> dict[str, int]:
        """Push a notification payload to every subscription of the owner.

        The fan-out runs in a worker thread because it **blocks**:
        ``pywebpush`` posts with ``requests``, and this is an ``async`` route on
        the same event loop that streams patches over WebSocket/SSE. Measured
        with a sender sleeping 1 s and three subscriptions: called inline the
        request took 3.00 s and a 10 ms heartbeat on the same loop got **zero**
        ticks — every connected app frozen for the whole fan-out. Through
        ``run_in_threadpool`` the same request takes 3.01 s and the heartbeat
        keeps ticking (296 ticks, worst lateness 0.01 s).
        """
        outcomes = await run_in_threadpool(service.send_to_owner, owner, payload)
        return {"sent": sum(1 for o in outcomes if o.ok), "total": len(outcomes)}

    return router
