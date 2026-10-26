
import json
import logging
import os
import re
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen


logger = logging.getLogger(__name__)

CAPABILITY_PATTERN = re.compile(
    r"^[A-Za-z][A-Za-z0-9_-]{0,63}$"
)


DEFAULT_FRONTEND_SETTINGS = {
    "enabled": False,
    "label": "Ask AI",
    "size": 58,
    "backgroundMode": "gradient",
    "backgroundColor": "#215cff",
    "gradientEndColor": "#6e8dff",
    "textColor": "#ffffff",
    "fontSize": 13,
    "icon": "sparkles",
    "logoUrl": "",
    "shape": "oval",
    "displayMode": "logo-text",
    "entranceAnimation": "none",
    "attentionEffect": "none",
    "hoverEffect": "none",
    "clickEffect": "none",
    "chatWindowAnimation": "none",
    "welcomeBubbleEnabled": False,
    "welcomeMessage": "Hi! How can I help?",
    "welcomeDelaySeconds": 0,
    "notificationDotEnabled": False,
    "position": "bottom-right",
    "horizontalOffset": 24,
    "verticalOffset": 24,
    "mobileSize": 54,
}


def get_active_frontend_settings() -> dict:
    """Fetch only the active appearance settings through the protected Admin API."""
    admin_url = os.getenv("ORCHESTRATE_ADMIN_URL", "").rstrip("/")
    application_id = os.getenv("ORCHESTRATE_APPLICATION_ID", "").strip()
    api_key = os.getenv("ORCHESTRATE_INTERNAL_API_KEY", "")
    if not admin_url or not application_id or not api_key:
        raise RuntimeError("Orchestrate frontend settings connection is incomplete.")

    url = (
        f"{admin_url}/api/internal/applications/"
        f"{quote(application_id, safe='')}/frontend-settings/active"
    )
    request = Request(
        url,
        headers={"Accept": "application/json", "X-Internal-API-Key": api_key},
        method="GET",
    )
    try:
        with urlopen(request, timeout=5) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (HTTPError, URLError, TimeoutError, OSError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise RuntimeError("Could not load published frontend settings.") from exc

    settings = payload.get("settings") if isinstance(payload, dict) else None
    if not isinstance(settings, dict):
        raise RuntimeError("Orchestrate returned invalid frontend settings.")

    merged = {**DEFAULT_FRONTEND_SETTINGS, **settings}
    legacy_sizes = {"small": 46, "medium": 58, "large": 68}
    if isinstance(merged.get("size"), str) and merged["size"] in legacy_sizes:
        merged["size"] = legacy_sizes[merged["size"]]
    if (
        type(merged.get("enabled")) is not bool
        or not isinstance(merged.get("label"), str)
        or not merged["label"].strip()
        or len(merged["label"]) > 24
        or type(merged.get("size")) is not int
        or not 44 <= merged["size"] <= 100
        or not isinstance(merged.get("backgroundMode"), str)
        or merged.get("backgroundMode") not in {"gradient", "solid", "soft-gradient", "dark-gradient", "radial-gradient", "aurora-gradient"}
        or not isinstance(merged.get("shape"), str)
        or merged.get("shape") not in {"circle", "oval", "pill", "rounded-square", "soft-square", "rounded-rectangle", "rounded-triangle", "soft-triangle", "rounded-diamond", "rounded-hexagon"}
        or not isinstance(merged.get("displayMode"), str)
        or merged.get("displayMode") not in {"logo-only", "logo-text", "text-only"}
        or merged.get("entranceAnimation") not in {"none", "fade", "slide-up", "pop", "bounce"}
        or merged.get("attentionEffect") not in {"none", "pulse", "glow"}
        or merged.get("hoverEffect") not in {"none", "lift", "grow", "glow"}
        or merged.get("clickEffect") not in {"none", "press"}
        or merged.get("chatWindowAnimation") not in {"none", "fade", "slide-up", "scale"}
        or type(merged.get("welcomeBubbleEnabled")) is not bool
        or not isinstance(merged.get("welcomeMessage"), str)
        or len(merged.get("welcomeMessage", "")) > 120
        or type(merged.get("welcomeDelaySeconds")) is not int
        or not 0 <= merged.get("welcomeDelaySeconds", -1) <= 30
        or type(merged.get("notificationDotEnabled")) is not bool
        or merged.get("position") not in {"bottom-right", "bottom-left"}
        or type(merged.get("horizontalOffset")) is not int
        or not 8 <= merged.get("horizontalOffset", -1) <= 80
        or type(merged.get("verticalOffset")) is not int
        or not 8 <= merged.get("verticalOffset", -1) <= 80
        or type(merged.get("mobileSize")) is not int
        or not 44 <= merged.get("mobileSize", -1) <= 80
        or not isinstance(merged.get("icon"), str)
        or merged.get("icon") not in {"sparkles", "chat", "bot", "none"}
        or type(merged.get("fontSize")) is not int
        or not 10 <= merged["fontSize"] <= 24
        or any(not isinstance(merged.get(key), str) or not re.fullmatch(r"#[0-9A-Fa-f]{6}", merged[key]) for key in ("backgroundColor", "gradientEndColor", "textColor"))
        or not isinstance(merged.get("logoUrl"), str)
    ):
        raise RuntimeError("Orchestrate returned invalid frontend settings.")
    return merged


def get_active_application_config() -> dict:
    """
    Fetch and validate the published configuration for this
    chatbot deployment, including public read-only integrations.
    """

    admin_url = os.getenv("ORCHESTRATE_ADMIN_URL", "").rstrip("/")
    application_id = os.getenv(
        "ORCHESTRATE_APPLICATION_ID", ""
    ).strip()
    api_key = os.getenv("ORCHESTRATE_INTERNAL_API_KEY", "")

    if not admin_url or not application_id or not api_key:
        raise RuntimeError(
            "Orchestrate connection settings are incomplete."
        )

    url = (
        f"{admin_url}/api/internal/applications/"
        f"{quote(application_id, safe='')}/active"
    )

    request = Request(
        url,
        headers={
            "Accept": "application/json",
            "X-Internal-API-Key": api_key,
        },
        method="GET",
    )

    try:
        with urlopen(request, timeout=5) as response:
            payload = json.loads(response.read().decode("utf-8"))

    except HTTPError as exc:
        if exc.code == 404:
            raise RuntimeError(
                "No published configuration exists for this application."
            ) from None

        if exc.code in (401, 403):
            raise RuntimeError(
                "Orchestrate rejected the internal API credentials."
            ) from None

        raise RuntimeError(
            f"Orchestrate configuration request failed (HTTP {exc.code})."
        ) from None

    except (URLError, TimeoutError, OSError):
        raise RuntimeError(
            "Orchestrate is unavailable. Check that its backend is running."
        ) from None

    except (json.JSONDecodeError, UnicodeDecodeError):
        raise RuntimeError(
            "Orchestrate returned an invalid configuration response."
        ) from None

    config = payload.get("configuration")

    if not isinstance(config, dict):
        raise RuntimeError(
            "Orchestrate returned an invalid application configuration."
        )

    application_name = config.get("applicationName")
    system_instructions = config.get("systemInstructions")

    if not isinstance(application_name, str) or not application_name.strip():
        raise RuntimeError("The published application name is missing.")

    if (
        not isinstance(system_instructions, str)
        or not system_instructions.strip()
    ):
        raise RuntimeError("Published system instructions are missing.")

    raw_domains = config.get("domains", "")

    if isinstance(raw_domains, str):
        domains = [
            domain.strip()
            for domain in raw_domains.split(",")
            if domain.strip()
        ]
    elif isinstance(raw_domains, list):
        domains = [
            str(domain).strip()
            for domain in raw_domains
            if str(domain).strip()
        ]
    else:
        domains = []

    description = config.get("description", "")
    purpose = config.get("purpose", "")

    if not isinstance(description, str):
        description = ""

    if not isinstance(purpose, str):
        purpose = ""

    # Preserve the published knowledge sources.
    raw_knowledge = config.get("knowledge", {})

    if not isinstance(raw_knowledge, dict):
        raise RuntimeError(
            "Published knowledge configuration is invalid."
        )

    knowledge_sources = raw_knowledge.get("sources", [])

    if not isinstance(knowledge_sources, list):
        raise RuntimeError(
            "Published knowledge sources are invalid."
        )

    knowledge_set_id = config.get("knowledgeSetId")

    if (
        not isinstance(knowledge_set_id, str)
        or not knowledge_set_id.strip()
    ):
        knowledge_set_id = None

    # Convert published integration records into runtime configuration.
    raw_integrations = config.get("integrations", [])

    if not isinstance(raw_integrations, list):
        raise RuntimeError(
            "Published API integrations must be a list."
        )

    capabilities = {}
    api_endpoints = {}

    for item in raw_integrations:
        if not isinstance(item, dict):
            raise RuntimeError(
                "A published API integration is invalid."
            )

        capability = item.get("capability")
        endpoint_url = item.get("url")
        method = item.get("method")
        access_type = item.get("accessType")

        if (
            not isinstance(capability, str)
            or not CAPABILITY_PATTERN.fullmatch(capability)
        ):
            raise RuntimeError(
                "A published API capability name is invalid."
            )

        if (
            not isinstance(endpoint_url, str)
            or not endpoint_url.strip()
        ):
            raise RuntimeError(
                "A published API endpoint URL is missing."
            )

        if not isinstance(method, str) or method.upper() != "GET":
            raise RuntimeError(
                "Only GET integrations are supported."
            )

        if access_type not in {"public", "authenticated"}:
            raise RuntimeError(
                "A published API access type is invalid."
            )

        if capability in api_endpoints:
            raise RuntimeError(
                "Published API capability names must be unique."
            )

        if access_type == "authenticated":
            raise RuntimeError(
                f"Authenticated API integration '{capability}' is not supported: "
                "trusted customer identity and per-customer authorization are not configured."
            )

        capabilities[capability] = {
            "sources": ["api"],
            "description": (
                f"Read information using the configured "
                f"{capability.replace('_', ' ')} API."
            ),
        }


        configured_url = endpoint_url.strip()

        # Treat named placeholders in the URL path as tool parameters.
        path_parameter_names = list(
            dict.fromkeys(
                re.findall(
                    r"\{([A-Za-z_][A-Za-z0-9_]*)\}",
                    configured_url,
                )
            )
        )

        unresolved_url = re.sub(
            r"\{[A-Za-z_][A-Za-z0-9_]*\}",
            "",
            configured_url,
        )

        if "{" in unresolved_url or "}" in unresolved_url:
            raise RuntimeError(
                "A published API URL contains an invalid parameter placeholder."
            )

        path_params = {
            name: "{" + name + "}"
            for name in path_parameter_names
        }

        api_endpoints[capability] = {
            "url": configured_url,
            "method": "GET",
            "operation": "read",
            "access_type": "public",
            "authentication": {"type": "none"},
            "path_params": path_params,
        }


    return {
        "application_id": application_id,
        "active_version": payload.get("activeVersion"),
        "application_name": application_name.strip(),
        "description": description.strip() or purpose.strip(),
        "domains": domains,
        "system_instructions": system_instructions.strip(),
        "capabilities": capabilities,
        "knowledge": {"sources": knowledge_sources},
        "knowledge_set_id": knowledge_set_id,
        "api_endpoints": api_endpoints,
        "allow_knowledge": config.get("allowKnowledge") is True,
        "allow_read_only_apis": (
            config.get("allowReadOnlyApis") is True
        ),
    }
