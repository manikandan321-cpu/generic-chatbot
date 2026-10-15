import ipaddress
import json
import os
import re
from urllib.parse import quote, urlsplit
import socket
from app.integrations.safe_http import pinned_request



import requests

from app.integrations.auth import apply_authentication


REQUEST_TIMEOUT = (3.05, 10)
MAX_RESPONSE_BYTES = 2_000_000
ALLOWED_READ_METHODS = {"GET"}

LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1"}

# Known cloud metadata destinations must not be called through this client,
# even when a matching API_ALLOWED_HOSTS entry is accidentally configured.
METADATA_HOSTS = {
    "metadata",
    "metadata.google",
    "metadata.google.internal",
    "metadata.azure.com",
    "instance-data",
}

METADATA_IPS = {
    "169.254.169.254",
    "169.254.170.2",
    "100.100.100.100",
    "100.100.100.200",
    "fd00:ec2::254",
}

METADATA_HOST_SUFFIXES = (
    ".metadata.google",
    ".metadata.google.internal",
)

LOCAL_ONLY_SUFFIXES = (
    ".local",
    ".internal",
    ".lan",
    ".home.arpa",
)


def _render_template(value, parameters, field_name):
    """Resolve a configured value using request parameters."""

    if not isinstance(value, str):
        if isinstance(value, (int, float, bool)):
            return value

        raise ValueError(
            f"Invalid configured value for '{field_name}'."
        )

    try:
        return value.format(**parameters)
    except (KeyError, IndexError, ValueError, AttributeError) as exc:
        raise ValueError(
            f"Could not resolve configured template '{field_name}'."
        ) from exc


def _get_environment():
    """Return the configured application environment."""

    return os.getenv("APP_ENV", "development").strip().lower()


def _normalize_hostname(hostname):
    """Normalize a hostname or IP literal for security comparisons."""

    if not isinstance(hostname, str) or not hostname:
        raise ValueError("The configured API hostname is invalid.")

    # Scoped IPv6 addresses are not supported.
    if "%" in hostname:
        raise ValueError("Scoped IP addresses are not allowed.")

    try:
        return ipaddress.ip_address(hostname).compressed.lower()
    except ValueError:
        pass

    try:
        normalized = (
            hostname.encode("idna")
            .decode("ascii")
            .lower()
            .rstrip(".")
        )
    except UnicodeError as exc:
        raise ValueError(
            "The configured API hostname is invalid."
        ) from exc

    if not normalized or len(normalized) > 253:
        raise ValueError("The configured API hostname is invalid.")

    labels = normalized.split(".")

    for label in labels:
        if (
            len(label) > 63
            or not re.fullmatch(
                r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?",
                label,
            )
        ):
            raise ValueError("The configured API hostname is invalid.")

    # Reject non-standard numeric/hexadecimal IP spellings such as 127.1
    # and 2130706433 instead of treating them as ordinary DNS names.
    if all(
        re.fullmatch(r"(?:[0-9]+|0x[0-9a-f]+)", label)
        for label in labels
    ):
        raise ValueError(
            "Numeric hostnames must use a standard IP address format."
        )

    return normalized


def _get_allowed_authorities():
    """Load explicitly approved API destinations from API_ALLOWED_HOSTS.

    The environment variable is a comma-separated list of hostnames with
    optional ports, for example: api.example.com,internal.example.com:8443.
    An entry without a port permits the HTTPS default port (443) only.
    """

    configured = os.getenv("API_ALLOWED_HOSTS", "").strip()

    if not configured:
        return None

    entries = [entry.strip() for entry in configured.split(",")]

    if any(not entry for entry in entries):
        raise ValueError(
            "API_ALLOWED_HOSTS contains an empty entry."
        )

    allowed = set()

    for entry in entries:
        if (
            any(character.isspace() for character in entry)
            or "*" in entry
            or "://" in entry
            or "\\" in entry
        ):
            raise ValueError(
                "API_ALLOWED_HOSTS must contain explicit hostnames "
                "with optional ports, not wildcards or URLs."
            )

        try:
            parsed = urlsplit(f"//{entry}")
            hostname = parsed.hostname
            port = parsed.port
        except ValueError as exc:
            raise ValueError(
                "API_ALLOWED_HOSTS contains an invalid entry."
            ) from exc

        if (
            not hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.path
            or parsed.query
            or parsed.fragment
            or parsed.netloc != entry
            or entry.endswith(":")
        ):
            raise ValueError(
                "API_ALLOWED_HOSTS entries must be hostnames "
                "with optional ports only."
            )

        normalized_host = _normalize_hostname(hostname)

        if port is not None and not 1 <= port <= 65535:
            raise ValueError(
                "API_ALLOWED_HOSTS contains an invalid port."
            )

        authority = (
            normalized_host,
            port if port is not None else 443,
        )

        if authority in allowed:
            raise ValueError(
                "API_ALLOWED_HOSTS contains duplicate entries."
            )

        allowed.add(authority)

    return allowed


def _is_metadata_destination(hostname, address):
    """Identify known cloud metadata hostnames and IP addresses."""

    if hostname in METADATA_HOSTS:
        return True

    if any(
        hostname.endswith(suffix)
        for suffix in METADATA_HOST_SUFFIXES
    ):
        return True

    if address is not None:
        if isinstance(address, ipaddress.IPv6Address):
            # Keep ordinary IPv6 addresses intact; ipv4_mapped is None
            # for non-mapped IPv6 addresses such as fd00::/8.
            effective_address = address.ipv4_mapped or address
        else:
            effective_address = address

        if (
            effective_address is not None
            and effective_address.compressed.lower() in METADATA_IPS
        ):
            return True

    return False

def _validate_resolved_public_addresses(
    hostname,
    port,
    *,
    allow_loopback=False,
):
    """Resolve a hostname and return only validated destination IPs."""

    try:
        results = socket.getaddrinfo(
            hostname,
            port,
            type=socket.SOCK_STREAM,
        )
    except OSError as exc:
        raise ValueError(
            "The configured API hostname could not be resolved safely."
        ) from exc

    if not results:
        raise ValueError(
            "The configured API hostname returned no DNS addresses."
        )

    validated_addresses = []

    for result in results:
        try:
            raw_address = result[4][0].split("%", 1)[0]
            resolved_address = ipaddress.ip_address(raw_address)
        except (IndexError, TypeError, ValueError) as exc:
            raise ValueError(
                "The configured API hostname returned an invalid DNS address."
            ) from exc

        if isinstance(resolved_address, ipaddress.IPv6Address):
            effective_address = (
                resolved_address.ipv4_mapped or resolved_address
            )
        else:
            effective_address = resolved_address

        if _is_metadata_destination(hostname, effective_address):
            raise ValueError(
                "Cloud metadata destinations are not allowed."
            )

        if allow_loopback:
            if not effective_address.is_loopback:
                raise ValueError(
                    "The configured loopback hostname resolved "
                    "to a non-loopback IP destination."
                )
        elif not effective_address.is_global:
            raise ValueError(
                "The configured API hostname resolves to a "
                "non-public IP destination."
            )

        validated_addresses.append(effective_address.compressed)

    # Return unique IPs, preserving resolver order.
    return tuple(dict.fromkeys(validated_addresses))

def _validate_url(url, *, include_pinned_ips=False):
    """Validate a configured API URL before making a request.

    In production, API_ALLOWED_HOSTS must explicitly list every permitted
    API destination. When configured in any environment, the allowlist is
    enforced. Known metadata destinations are always denied.
    """

    if not isinstance(url, str) or not url.strip():
        raise ValueError("The configured API URL is invalid.")

    if any(
        character.isspace()
        or ord(character) < 32
        or ord(character) == 127
        for character in url
    ) or "\\" in url:
        raise ValueError(
            "The configured API URL contains invalid characters."
        )

    try:
        parsed = urlsplit(url)
        hostname = parsed.hostname
        port = parsed.port
    except ValueError as exc:
        raise ValueError(
            "The configured API URL is invalid."
        ) from exc

    if parsed.scheme not in {"https", "http"}:
        raise ValueError(
            "API URLs must use HTTPS, except for loopback development."
        )

    if not hostname or not parsed.netloc or parsed.netloc.endswith(":"):
        raise ValueError(
            "The configured API URL has no valid hostname or port."
        )

    if port is not None and not 1 <= port <= 65535:
        raise ValueError(
            "The configured API URL has an invalid port."
        )

    if parsed.username is not None or parsed.password is not None:
        raise ValueError(
            "Credentials must not be embedded in API URLs."
        )

    if parsed.fragment:
        raise ValueError(
            "The configured API URL must not contain a fragment."
        )

    if re.search(r"\{[^{}]+\}", url):
        raise ValueError(
            "The configured API URL contains an unresolved placeholder."
        )

    normalized_host = _normalize_hostname(hostname)
    environment = _get_environment()
    allowed_authorities = _get_allowed_authorities()

    try:
        address = ipaddress.ip_address(normalized_host)
    except ValueError:
        address = None

    if isinstance(address, ipaddress.IPv6Address):
        # Keep ordinary IPv6 addresses intact; ipv4_mapped is None
        # for non-mapped IPv6 addresses such as fd00::/8.
        effective_address = address.ipv4_mapped or address
    else:
        effective_address = address

    is_loopback = (
        normalized_host in LOOPBACK_HOSTS
        or normalized_host.endswith(".localhost")
        or (
            effective_address is not None
            and effective_address.is_loopback
        )
    )

    # Metadata endpoints remain forbidden even if mistakenly allowlisted.
    if _is_metadata_destination(normalized_host, address):
        raise ValueError(
            "Cloud metadata destinations are not allowed."
        )

    if environment == "production" and is_loopback:
        raise ValueError(
            "Loopback destinations are not allowed in production."
        )

    if parsed.scheme == "http" and not is_loopback:
        raise ValueError(
            "Plain HTTP is allowed only for loopback development URLs."
        )

    request_port = port or (443 if parsed.scheme == "https" else 80)
    authority = (normalized_host, request_port)
    explicitly_allowed = (
        allowed_authorities is not None
        and authority in allowed_authorities
    )

    if effective_address is not None:
        if (
            effective_address.is_link_local
            or effective_address.is_multicast
            or effective_address.is_unspecified
            or effective_address.is_reserved
        ):
            raise ValueError(
                "Reserved, link-local, multicast, and unspecified "
                "IP destinations are not allowed."
            )

        if (
            not effective_address.is_global
            and not is_loopback
            and not explicitly_allowed
        ):
            raise ValueError(
                "Non-public IP destinations require an explicit "
                "API_ALLOWED_HOSTS entry."
            )

    if (
        normalized_host.endswith(LOCAL_ONLY_SUFFIXES)
        and not explicitly_allowed
    ):
        raise ValueError(
            "Local-only hostnames require an explicit allowlist entry "
            "in API_ALLOWED_HOSTS."
        )

    if (
        address is None
        and "." not in normalized_host
        and normalized_host != "localhost"
        and not explicitly_allowed
    ):
        raise ValueError(
            "Single-label hostnames require an explicit "
            "API_ALLOWED_HOSTS entry."
        )

    if environment == "production" and allowed_authorities is None:
        raise ValueError(
            "API_ALLOWED_HOSTS must be configured in production."
        )

    if (
        allowed_authorities is not None
        and not explicitly_allowed
    ):
        raise ValueError(
            "The API destination is not included in API_ALLOWED_HOSTS."
        )

    # Resolve once and retain the validated addresses for the connection.
    pinned_ips = ()

    if address is not None:
        pinned_ips = (address.compressed,)
    elif include_pinned_ips or not is_loopback:
        pinned_ips = _validate_resolved_public_addresses(
            normalized_host,
            request_port,
            allow_loopback=is_loopback,
        )

    if include_pinned_ips:
        if not pinned_ips:
            raise ValueError(
                "The configured API hostname returned no DNS addresses."
            )
        return url, pinned_ips

    return url


def _read_response_json(response):
    """Read a bounded response body and decode JSON safely."""

    content_length = response.headers.get("Content-Length")

    if content_length:
        try:
            declared_length = int(content_length)
        except (TypeError, ValueError):
            declared_length = None

        if (
            declared_length is not None
            and declared_length > MAX_RESPONSE_BYTES
        ):
            raise ValueError(
                "The application API response is too large."
            )

    response_content = bytearray()

    for chunk in response.iter_content(chunk_size=64 * 1024):
        if not chunk:
            continue

        if len(response_content) + len(chunk) > MAX_RESPONSE_BYTES:
            raise ValueError(
                "The application API response is too large."
            )

        response_content.extend(chunk)

    if not response_content:
        raise ValueError(
            "The application API returned an empty JSON response."
        )

    try:
        return json.loads(bytes(response_content))
    except (ValueError, UnicodeDecodeError) as exc:
        raise ValueError(
            "The application API returned an invalid JSON response."
        ) from exc


def call_api(
    endpoint_config: dict,
    parameters: dict,
):
    """Call a configured read-only application API.

    Validates endpoint configuration, encodes path parameters, disables
    redirects, applies timeouts and limits response size.
    """

    if not isinstance(endpoint_config, dict):
        raise ValueError(
            "The API endpoint configuration is invalid."
        )

    if not isinstance(parameters, dict):
        raise ValueError(
            "The API request parameters are invalid."
        )

    operation = str(
        endpoint_config.get("operation", "read")
    ).strip().lower()

    if operation != "read":
        raise ValueError(
            "Only read operations are allowed."
        )

    method = str(
        endpoint_config.get("method", "")
    ).strip().upper()

    if method not in ALLOWED_READ_METHODS:
        raise ValueError(
            "Only GET requests are allowed for read-only tools."
        )

    url = endpoint_config.get("url")

    path_params = endpoint_config.get("path_params", {}) or {}
    query_templates = endpoint_config.get("query_params", {}) or {}
    header_templates = endpoint_config.get("headers", {}) or {}
    body_templates = endpoint_config.get("body", {}) or {}

    if not all(
        isinstance(section, dict)
        for section in (
            path_params,
            query_templates,
            header_templates,
            body_templates,
        )
    ):
        raise ValueError(
            "The API endpoint contains an invalid parameter section."
        )

    if body_templates:
        raise ValueError(
            "GET endpoints must not configure a request body."
        )

    # Resolve and URL-encode each configured path parameter.
    for key, template in path_params.items():
        placeholder = "{" + str(key) + "}"

        if not isinstance(url, str) or placeholder not in url:
            raise ValueError(
                f"Configured path parameter '{key}' "
                "is not present in the URL."
            )

        value = _render_template(
            template,
            parameters,
            f"path_params.{key}",
        )

        if value is None:
            raise ValueError(
                f"Configured path parameter '{key}' "
                "resolved to no value."
            )

        url = url.replace(
            placeholder,
            quote(str(value), safe=""),
        )

    url, pinned_ips = _validate_url(
    url,
    include_pinned_ips=True,
)

    # Build query parameters.
    query_params = {}

    for key, template in query_templates.items():
        query_params[key] = _render_template(
            template,
            parameters,
            f"query_params.{key}",
        )

    # Resolve configured headers.
    headers = {}

    for key, template in header_templates.items():
        value = _render_template(
            template,
            parameters,
            f"headers.{key}",
        )

        if not isinstance(value, str):
            raise ValueError(
                f"Configured header '{key}' must resolve to text."
            )

        headers[key] = value

    headers.setdefault("Accept", "application/json")

    # Apply authentication without logging secret values.
    authentication = endpoint_config.get(
        "authentication",
        {"type": "none"},
    )

    if not isinstance(authentication, dict):
        raise ValueError(
            "The API authentication configuration is invalid."
        )

    headers = apply_authentication(
        headers,
        authentication,
    )

    try:
        with pinned_request(
            method=method,
            url=url,
            pinned_ips=pinned_ips,
            params=query_params,
            headers=headers,
            timeout=REQUEST_TIMEOUT,
            allow_redirects=False,
            stream=True,
        ) as response:

            # Redirects are rejected rather than followed.
            if 300 <= response.status_code < 400:
                raise ValueError(
                    "The application API returned a redirect, "
                    "which is not allowed."
                )

            if response.status_code == 401:
                raise ValueError(
                    "The application API rejected authentication."
                )

            if response.status_code == 403:
                raise ValueError(
                    "The application API denied access."
                )

            if response.status_code == 404:
                raise ValueError(
                    "The configured application API endpoint "
                    "was not found."
                )

            if response.status_code == 429:
                raise ValueError(
                    "The application API rate limit was reached."
                )

            if response.status_code >= 500:
                raise ValueError(
                    "The application API is temporarily unavailable."
                )

            if not response.ok:
                raise ValueError(
                    f"The application API returned HTTP "
                    f"{response.status_code}."
                )

            return _read_response_json(response)

    except requests.exceptions.Timeout as exc:
        raise ValueError(
            "The application API request timed out."
        ) from exc

    except requests.exceptions.SSLError as exc:
        raise ValueError(
            "The application API TLS connection failed."
        ) from exc

    except requests.exceptions.ConnectionError as exc:
        raise ValueError(
            "The application API could not be reached."
        ) from exc

    except requests.exceptions.RequestException as exc:
        raise ValueError(
            "The application API request failed."
        ) from exc
