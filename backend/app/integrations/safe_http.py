"""Outbound HTTP transport that connects only to prevalidated IP addresses.

Callers must validate the destination URL and resolve/validate its addresses
before passing those addresses to ``pinned_request``. The original hostname is
kept in the request URL so urllib3 still uses it for the Host header, TLS SNI,
and certificate hostname verification.
"""

from __future__ import annotations

from contextlib import contextmanager
import ipaddress
import sys
from typing import Iterator

import requests
from requests.adapters import HTTPAdapter
from urllib3.connection import HTTPConnection, HTTPSConnection
from urllib3.connectionpool import HTTPConnectionPool, HTTPSConnectionPool
from urllib3.exceptions import NewConnectionError
from urllib3.poolmanager import PoolManager
from urllib3.util.connection import create_connection


MAX_PINNED_ADDRESSES = 4


def _canonical_ip(value: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address:
    """Parse an IP and normalize IPv4-mapped IPv6 addresses to IPv4."""
    address = ipaddress.ip_address(str(value).split("%", 1)[0])
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped:
        return address.ipv4_mapped
    return address


class _PinnedConnectionMixin:
    """Connect to an IP list without resolving the original hostname again."""

    _pinned_ips: tuple[str, ...] = ()

    def _new_conn(self):
        last_error: BaseException | None = None

        if not self._pinned_ips:
            raise NewConnectionError(
                self, "No prevalidated destination IP addresses were supplied."
            )

        for raw_address in self._pinned_ips:
            sock = None
            try:
                destination = _canonical_ip(raw_address)
                # Connect to the validated literal IP, not the URL hostname.
                sock = create_connection(
                    (destination.compressed, self.port),
                    self.timeout,
                    source_address=self.source_address,
                    socket_options=self.socket_options,
                )

                # Fail closed if the connected peer is not the chosen IP.
                peer = _canonical_ip(sock.getpeername()[0])
                if peer != destination:
                    raise OSError(
                        "The connected peer did not match the pinned destination IP."
                    )

                # Preserve the standard http.client audit event.
                sys.audit("http.client.connect", self, self.host, self.port)
                return sock
            except (OSError, TypeError, ValueError) as exc:
                last_error = exc
                if sock is not None:
                    try:
                        sock.close()
                    except OSError:
                        pass

        raise NewConnectionError(
            self, "Could not connect to a prevalidated destination IP."
        ) from last_error


class _PinnedHTTPConnection(_PinnedConnectionMixin, HTTPConnection):
    pass


class _PinnedHTTPSConnection(_PinnedConnectionMixin, HTTPSConnection):
    pass


class _PinnedPoolManager(PoolManager):
    """A per-request manager whose connection classes have fixed IP lists."""

    def __init__(self, *, pinned_ips: tuple[str, ...], **kwargs):
        super().__init__(**kwargs)
        pinned_ips = tuple(pinned_ips)

        pinned_http_connection = type(
            "RequestPinnedHTTPConnection",
            (_PinnedHTTPConnection,),
            {"_pinned_ips": pinned_ips},
        )
        pinned_https_connection = type(
            "RequestPinnedHTTPSConnection",
            (_PinnedHTTPSConnection,),
            {"_pinned_ips": pinned_ips},
        )

        self.pool_classes_by_scheme = {
            "http": type(
                "RequestPinnedHTTPConnectionPool",
                (HTTPConnectionPool,),
                {"ConnectionCls": pinned_http_connection},
            ),
            "https": type(
                "RequestPinnedHTTPSConnectionPool",
                (HTTPSConnectionPool,),
                {"ConnectionCls": pinned_https_connection},
            ),
        }


class _PinnedHTTPAdapter(HTTPAdapter):
    """Requests adapter scoped to one request's validated IP addresses."""

    def __init__(self, pinned_ips: tuple[str, ...] | list[str]):
        unique_ips = []
        for raw_address in pinned_ips:
            normalized = _canonical_ip(raw_address).compressed
            if normalized not in unique_ips:
                unique_ips.append(normalized)

        if not unique_ips:
            raise ValueError("No validated destination IP addresses were supplied.")

        # Bound sequential connection attempts; every DNS answer has already
        # been checked by the caller before this list is passed here.
        self._pinned_ips = tuple(unique_ips[:MAX_PINNED_ADDRESSES])
        super().__init__(
            pool_connections=1,
            pool_maxsize=1,
            max_retries=0,
            pool_block=True,
        )

    def init_poolmanager(self, connections, maxsize, block=False, **pool_kwargs):
        self.poolmanager = _PinnedPoolManager(
            num_pools=connections,
            maxsize=maxsize,
            block=block,
            pinned_ips=self._pinned_ips,
            **pool_kwargs,
        )

    def proxy_manager_for(self, proxy, **proxy_kwargs):
        # A proxy would resolve the destination independently, bypassing pins.
        raise ValueError(
            "Proxy requests are not supported by the pinned outbound transport."
        )


@contextmanager
def pinned_request(method: str, url: str, pinned_ips, **kwargs) -> Iterator[requests.Response]:
    """Make a streamed request through a pinned transport.

    ``pinned_ips`` must come from the URL validator's immediately preceding
    destination-resolution and IP-policy check. Redirects and environment
    proxies are disabled so the transport cannot silently change destinations.
    """
    if not isinstance(pinned_ips, (list, tuple)) or not pinned_ips:
        raise ValueError("No validated destination IP addresses were supplied.")

    allow_redirects = kwargs.pop("allow_redirects", False)
    if allow_redirects is not False:
        raise ValueError("Redirects are not allowed for outbound requests.")

    if not kwargs.get("verify", True):
        raise ValueError(
            "TLS certificate verification cannot be disabled."
        )

    if kwargs.get("proxies"):
        raise ValueError(
            "Proxy requests are not supported by the pinned outbound transport."
        )

    with requests.Session() as session:
        session.trust_env = False
        adapter = _PinnedHTTPAdapter(pinned_ips)
        session.mount("http://", adapter)
        session.mount("https://", adapter)

        with session.request(
            method=method,
            url=url,
            allow_redirects=False,
            **kwargs,
        ) as response:
            yield response
