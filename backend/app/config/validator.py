ALLOWED_AUTH_TYPES = {
    "none",
    "bearer",
    "api_key",
}

ALLOWED_CAPABILITY_SOURCES = {
    "knowledge",
    "api",
}


def validate_application_config(
    config: dict,
):
    """
    Validate the configuration for the
    host application using this chatbot.
    """

    errors = []

    # -----------------------------
    # Basic application information
    # -----------------------------

    if not config.get("application_name"):
        errors.append(
            "application_name is required."
        )

    if not config.get("description"):
        errors.append(
            "description is required."
        )

    domains = config.get("domains")

    if not isinstance(domains, list):
        errors.append(
            "domains must be a list."
        )

    # -----------------------------
    # Capability configuration
    # -----------------------------

    capabilities = config.get(
        "capabilities"
    )

    if not isinstance(capabilities, dict):
        errors.append(
            "capabilities must be a dictionary."
        )
        capabilities = {}

    for capability, capability_config in capabilities.items():

        if not isinstance(
            capability_config,
            dict,
        ):
            errors.append(
                f"Capability '{capability}' "
                "must be a dictionary."
            )
            continue

        sources = capability_config.get(
            "sources",
            [],
        )

        if not isinstance(sources, list):
            errors.append(
                f"Capability '{capability}' "
                "sources must be a list."
            )
            continue

        for source in sources:
            if source not in ALLOWED_CAPABILITY_SOURCES:
                errors.append(
                    f"Capability '{capability}' "
                    f"uses unsupported source '{source}'."
                )
        # -----------------------------
    # Knowledge configuration
    # -----------------------------

    knowledge = config.get(
        "knowledge",
        {},
    )

    if not isinstance(knowledge, dict):
        errors.append(
            "knowledge must be a dictionary."
        )
        knowledge = {}

    knowledge_sources = knowledge.get(
        "sources",
        [],
    )

    if not isinstance(
        knowledge_sources,
        list,
    ):
        errors.append(
            "knowledge.sources must be a list."
        )
        knowledge_sources = []

    for source in knowledge_sources:

        if not isinstance(source, dict):
            errors.append(
                "Each knowledge source must be a dictionary."
            )
            continue

        source_id = source.get("id")

        if not source_id:
            errors.append(
                "Each knowledge source requires an id."
            )

        source_type = source.get("type")

        if source_type not in {
            "file",
            "url",
        }:
            errors.append(
                f"Knowledge source '{source_id}' "
                "must have type 'file' or 'url'."
            )

        location = source.get("location")

        if not location:
            errors.append(
                f"Knowledge source '{source_id}' "
                "is missing location."
            )

        source_capabilities = source.get(
            "capabilities",
            [],
        )

        if not isinstance(
            source_capabilities,
            list,
        ):
            errors.append(
                f"Knowledge source '{source_id}' "
                "capabilities must be a list."
            )
            continue

        for capability in source_capabilities:

            if capability not in capabilities:
                errors.append(
                    f"Knowledge source '{source_id}' "
                    f"references unknown capability "
                    f"'{capability}'."
                )
                continue

            capability_sources = capabilities[
                capability
            ].get(
                "sources",
                [],
            )

            if "knowledge" not in capability_sources:
                errors.append(
                    f"Knowledge source '{source_id}' "
                    f"is linked to capability "
                    f"'{capability}', but that capability "
                    "does not allow the 'knowledge' source."
                )

    # -----------------------------
    # API configuration
    # -----------------------------

    api_endpoints = config.get(
        "api_endpoints",
        {},
    )

    if not isinstance(api_endpoints, dict):
        errors.append(
            "api_endpoints must be a dictionary."
        )
        return errors

    # Every configured API must belong to
    # a capability that supports API data.
    for capability in api_endpoints:

        if capability not in capabilities:
            errors.append(
                f"API endpoint '{capability}' "
                "is configured but the capability "
                "does not exist."
            )
            continue

        sources = capabilities[
            capability
        ].get(
            "sources",
            [],
        )

        if "api" not in sources:
            errors.append(
                f"API endpoint '{capability}' "
                "is configured, but the capability "
                "does not allow the 'api' source."
            )

    # Validate every configured API.
    for capability, endpoint in api_endpoints.items():

        if not isinstance(endpoint, dict):
            errors.append(
                f"API configuration for '{capability}' "
                "must be a dictionary."
            )
            continue

        # HTTP method
        method = endpoint.get("method")

        if not method:
            errors.append(
                f"API '{capability}' is missing method."
            )

        # URL
        url = endpoint.get("url")

        if not url:
            errors.append(
                f"API '{capability}' is missing URL."
            )

        # Operation
        operation = endpoint.get(
            "operation",
            "read",
        )

        if operation != "read":
            errors.append(
                f"API '{capability}' uses operation "
                f"'{operation}'. Only 'read' operations "
                "are allowed for the AI."
            )

        # Request configuration
        for field in [
            "path_params",
            "query_params",
            "headers",
            "body",
        ]:
            value = endpoint.get(
                field,
                {},
            )

            if not isinstance(value, dict):
                errors.append(
                    f"API '{capability}' field "
                    f"'{field}' must be a dictionary."
                )

        # Response mapping
        response_mapping = endpoint.get(
            "response_mapping",
            {},
        )

        if not isinstance(
            response_mapping,
            dict,
        ):
            errors.append(
                f"API '{capability}' "
                "response_mapping must be a dictionary."
            )

        # Authentication
        authentication = endpoint.get(
            "authentication",
            {"type": "none"},
        )

        if not isinstance(
            authentication,
            dict,
        ):
            errors.append(
                f"API '{capability}' authentication "
                "must be a dictionary."
            )
            continue

        auth_type = authentication.get(
            "type",
            "none",
        )

        if auth_type not in ALLOWED_AUTH_TYPES:
            errors.append(
                f"API '{capability}' uses unsupported "
                f"authentication type '{auth_type}'."
            )

        if auth_type in {
            "bearer",
            "api_key",
        }:
            secret_env = authentication.get(
                "secret_env"
            )

            if not secret_env:
                errors.append(
                    f"API '{capability}' authentication "
                    "requires secret_env."
                )

        if auth_type == "api_key":
            header_name = authentication.get(
                "header_name"
            )

            if not header_name:
                errors.append(
                    f"API '{capability}' API-key "
                    "authentication requires header_name."
                )

    return errors