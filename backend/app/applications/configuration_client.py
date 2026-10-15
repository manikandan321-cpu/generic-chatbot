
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

        # Do not expose authenticated endpoints until the host app's
        # trusted customer identity and authorization context are wired in.
        if access_type == "authenticated":
            logger.warning(
                "Skipping authenticated integration '%s': "
                "trusted customer authorization is not configured.",
                capability,
            )
            continue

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
