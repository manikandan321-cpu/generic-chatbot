
import math
import re

from app.integrations.api_client import call_api

from app.tools.product_tools import (
    check_product_stock,
    get_product_price,
)
from app.security.permissions import is_operation_allowed


TOOL_REGISTRY = {
    "get_product_price": {
        "capability": "product_price",
        "operation": "read",
        "definition": {
            "type": "function",
            "function": {
                "name": "get_product_price",
                "description": "Get the price of a product from the configured application API.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "product_name": {
                            "type": "string",
                            "description": "The product name to look up.",
                            "minLength": 1,
                            "maxLength": 200,
                        }
                    },
                    "required": ["product_name"],
                    "additionalProperties": False,
                },
            },
        },
        "implementation": get_product_price,
    },
    "check_product_stock": {
        "capability": "product_stock",
        "operation": "read",
        "definition": {
            "type": "function",
            "function": {
                "name": "check_product_stock",
                "description": "Check stock information for a product using the configured application API.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "product_name": {
                            "type": "string",
                            "description": "The product name to look up.",
                            "minLength": 1,
                            "maxLength": 200,
                        }
                    },
                    "required": ["product_name"],
                    "additionalProperties": False,
                },
            },
        },
        "implementation": check_product_stock,
    },
}


def _is_api_capability_enabled(
    capability: str,
    capabilities: dict,
    api_endpoints: dict,
) -> bool:
    """Check that a capability and its read-only API are configured."""

    if not isinstance(capabilities, dict):
        return False

    if not isinstance(api_endpoints, dict):
        return False

    capability_config = capabilities.get(capability)

    if not isinstance(capability_config, dict):
        return False

    sources = capability_config.get("sources", [])

    if not isinstance(sources, (list, tuple, set)):
        return False

    if "api" not in sources:
        return False

    endpoint = api_endpoints.get(capability)

    if not isinstance(endpoint, dict):
        return False

    method = str(endpoint.get("method", "")).strip().upper()
    operation = str(endpoint.get("operation", "")).strip().lower()

    return method == "GET" and operation == "read"


_DYNAMIC_CAPABILITY_PATTERN = re.compile(
    r"^[A-Za-z][A-Za-z0-9_-]{0,58}$"
)


def _build_dynamic_api_tool(
    capability: str,
    capabilities: dict,
    api_endpoints: dict,
):
    """Build a dynamic tool for an approved public GET endpoint."""

    if (
        not isinstance(capability, str)
        or not _DYNAMIC_CAPABILITY_PATTERN.fullmatch(capability)
        or not isinstance(capabilities, dict)
        or not isinstance(api_endpoints, dict)
    ):
        return None

    registered_capabilities = {
        tool["capability"] for tool in TOOL_REGISTRY.values()
    }

    if capability in registered_capabilities:
        return None

    capability_config = capabilities.get(capability)
    endpoint = api_endpoints.get(capability)

    if (
        not isinstance(capability_config, dict)
        or not isinstance(endpoint, dict)
    ):
        return None

    sources = capability_config.get("sources", [])

    if (
        not isinstance(sources, (list, tuple, set))
        or "api" not in sources
    ):
        return None

    if not _is_api_capability_enabled(
        capability,
        capabilities,
        api_endpoints,
    ):
        return None

    # Authenticated APIs remain disabled until trusted customer
    # identity and per-customer authorization are implemented.
    if endpoint.get("access_type") != "public":
        return None

    authentication = endpoint.get(
        "authentication",
        {"type": "none"},
    )

    if (
        not isinstance(authentication, dict)
        or authentication.get("type", "none") != "none"
    ):
        return None

    tool_name = f"read_{capability}"

    if tool_name in TOOL_REGISTRY:
        return None

    # Build the AI's argument schema from configured URL placeholders.
    path_params = endpoint.get("path_params", {}) or {}

    if not isinstance(path_params, dict):
        return None

    properties = {}
    required = []

    for name, template in path_params.items():
        if (
            not isinstance(name, str)
            or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name)
            or template != "{" + name + "}"
        ):
            return None

        properties[name] = {
            "type": "string",
            "description": f"Value for the {name} URL path parameter.",
            "minLength": 1,
            "maxLength": 200,
        }
        required.append(name)

    description = capability_config.get("description")

    if not isinstance(description, str) or not description.strip():
        description = (
            f"Read information using the configured public API "
            f"capability '{capability}'."
        )

    return {
        "capability": capability,
        "operation": "read",
        "dynamic": True,
        "definition": {
            "type": "function",
            "function": {
                "name": tool_name,
                "description": description,
                "parameters": {
                    "type": "object",
                    "properties": properties,
                    "required": required,
                    "additionalProperties": False,
                },
            },
        },
    }




def get_available_tools(
    capabilities: dict,
    api_endpoints: dict | None = None,
):
    """
    Return approved fixed tools and configured public GET tools.
    """

    if api_endpoints is None:
        api_endpoints = {}

    if not isinstance(capabilities, dict):
        return []

    if not isinstance(api_endpoints, dict):
        return []

    available_tools = []

    # Existing, explicitly registered tools remain supported.
    for tool in TOOL_REGISTRY.values():
        capability = tool["capability"]
        operation = tool["operation"]

        if not is_operation_allowed(operation):
            continue

        if not _is_api_capability_enabled(
            capability,
            capabilities,
            api_endpoints,
        ):
            continue

        available_tools.append(tool["definition"])

    # Add dynamic tools only for configured public GET endpoints.
    if is_operation_allowed("read"):
        for capability in api_endpoints:
            dynamic_tool = _build_dynamic_api_tool(
                capability,
                capabilities,
                api_endpoints,
            )

            if dynamic_tool is not None:
                available_tools.append(
                    dynamic_tool["definition"]
                )

    return available_tools



def _validate_arguments(
    tool_name: str,
    definition: dict,
    arguments: dict,
) -> dict:
    """Validate tool arguments against the registered parameter schema."""

    if not isinstance(arguments, dict):
        raise ValueError(
            "Tool arguments must be a JSON object."
        )

    function_definition = definition.get("function", {})
    parameter_schema = function_definition.get(
        "parameters", {}
    )

    properties = parameter_schema.get("properties", {})
    required = parameter_schema.get("required", [])

    if not isinstance(properties, dict):
        raise ValueError(
            f"Invalid parameter schema for tool '{tool_name}'."
        )

    if not isinstance(required, list):
        raise ValueError(
            f"Invalid required-parameters schema for tool '{tool_name}'."
        )

    # Fail closed: reject all unregistered argument names.
    unexpected = set(arguments) - set(properties)

    if unexpected:
        raise ValueError(
            f"Unexpected argument(s) for tool '{tool_name}'."
        )

    for field in required:
        if field not in arguments or arguments[field] is None:
            raise ValueError(
                f"Required argument '{field}' is missing."
            )

    validated = {}

    for field, value in arguments.items():
        schema = properties[field]

        if not isinstance(schema, dict):
            raise ValueError(
                f"Invalid schema for argument '{field}'."
            )

        expected_type = schema.get("type")

        if expected_type == "string":
            if not isinstance(value, str):
                raise ValueError(
                    f"Argument '{field}' must be a string."
                )

            value = value.strip()

            if len(value) < schema.get("minLength", 0):
                raise ValueError(
                    f"Argument '{field}' is too short."
                )

            max_length = schema.get("maxLength")

            if max_length is not None and len(value) > max_length:
                raise ValueError(
                    f"Argument '{field}' is too long."
                )

        elif expected_type == "integer":
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError(
                    f"Argument '{field}' must be an integer."
                )

        elif expected_type == "number":
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(value)
            ):
                raise ValueError(
                    f"Argument '{field}' must be a finite number."
                )

        elif expected_type == "boolean":
            if not isinstance(value, bool):
                raise ValueError(
                    f"Argument '{field}' must be a Boolean."
                )

        elif expected_type == "object":
            if not isinstance(value, dict):
                raise ValueError(
                    f"Argument '{field}' must be an object."
                )

        elif expected_type == "array":
            if not isinstance(value, list):
                raise ValueError(
                    f"Argument '{field}' must be an array."
                )

        else:
            raise ValueError(
                f"Unsupported schema type for argument '{field}'."
            )

        if "enum" in schema and value not in schema["enum"]:
            raise ValueError(
                f"Argument '{field}' has an unsupported value."
            )

        validated[field] = value

    return validated



def execute_tool(
    tool_name: str,
    arguments: dict,
    capabilities: dict | None = None,
    api_endpoints: dict | None = None,
    allow_read_only_apis: bool = False,
):
    """
    Execute an approved fixed tool or a configured public GET tool.

    Configured API integrations require explicit application permission.
    Every external API request passes through the secured API client.
    """

    if capabilities is None:
        capabilities = {}

    if api_endpoints is None:
        api_endpoints = {}

    if not isinstance(capabilities, dict):
        raise PermissionError(
            "No application capabilities are configured."
        )

    if not isinstance(api_endpoints, dict):
        raise PermissionError(
            "No application API endpoints are configured."
        )

    # First, look for an existing approved tool.
    tool = TOOL_REGISTRY.get(tool_name)
    dynamic_tool = False

    # If it is not a fixed tool, resolve it against this application's
    # configured API integrations.
    if tool is None:
        for capability in api_endpoints:
            candidate = _build_dynamic_api_tool(
                capability,
                capabilities,
                api_endpoints,
            )

            if (
                candidate is not None
                and candidate["definition"]["function"]["name"]
                == tool_name
            ):
                tool = candidate
                dynamic_tool = True
                break

    if tool is None:
        raise ValueError("Unknown tool.")

    # Enforce the existing operation-level security policy.
    operation = tool["operation"]

    if not is_operation_allowed(operation):
        raise PermissionError(
            f"AI is not allowed to execute '{operation}' operations."
        )

    capability = tool["capability"]

    # The configured capability must be enabled for this application.
    if not _is_api_capability_enabled(
        capability,
        capabilities,
        api_endpoints,
    ):
        raise PermissionError(
            f"Tool capability '{capability}' is not enabled "
            "with a configured read-only API for this application."
        )

    # Validate arguments before executing anything.
    validated_arguments = _validate_arguments(
        tool_name,
        tool["definition"],
        arguments,
    )

    # BACKEND SECURITY CHECK:
    # Every API-backed tool requires explicit application permission.
    if allow_read_only_apis is not True:
        return {
            "success": False,
            "error": "permission_denied",
            "message": (
                "Read-only API integrations are disabled "
                "for this application."
            ),
        }

    # Handle configured API integrations separately from fixed tools.
    if dynamic_tool:

        # BACKEND SECURITY CHECK:
        # Deny API execution unless the application explicitly enables it.
        if allow_read_only_apis is not True:
            return {
                "success": False,
                "error": "permission_denied",
                "message": (
                    "Read-only API integrations are disabled "
                    "for this application."
                ),
            }

        endpoint_config = api_endpoints[capability]

        # Authenticated integrations are not supported by this path.
        if endpoint_config.get("access_type") != "public":
            raise PermissionError(
                "Authenticated integrations are not enabled."
            )

        authentication = endpoint_config.get(
            "authentication",
            {"type": "none"},
        )

        if (
            not isinstance(authentication, dict)
            or authentication.get("type", "none") != "none"
        ):
            raise PermissionError(
                "Authenticated integrations are not enabled."
            )

        # Execute through the secured API client.
        try:
            return call_api(
                endpoint_config,
                validated_arguments,
            )
        except ValueError:
            return {
                "success": False,
                "error": "live_data_unavailable",
                "message": (
                    "The configured public API could not be "
                    "retrieved right now."
                ),
            }

    # Pass the active application's configuration to the tool.
    implementation = tool["implementation"]

    return implementation(
        **validated_arguments,
        api_endpoints=api_endpoints,
    )