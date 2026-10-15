
import os
import re


SUPPORTED_AUTH_TYPES = {"none", "bearer", "api_key"}

# HTTP field names must follow the token syntax defined by HTTP.
_HEADER_NAME_PATTERN = re.compile(
    r"^[!#$%&'*+\-.^_`|~0-9A-Za-z]+$"
)

# Environment variable names use a conservative portable format.
_ENV_NAME_PATTERN = re.compile(
    r"^[A-Za-z_][A-Za-z0-9_]*$"
)


def apply_authentication(
    headers: dict,
    authentication: dict,
) -> dict:
    """
    Apply supported API authentication without logging credentials.

    Supported types:
      - none
      - bearer
      - api_key

    Returns a new headers dictionary, leaving the input unchanged.
    """

    if not isinstance(headers, dict):
        raise ValueError(
            "Request headers must be a dictionary."
        )

    if not isinstance(authentication, dict):
        raise ValueError(
            "API authentication configuration must be a dictionary."
        )

    result_headers = dict(headers)

    auth_type = authentication.get("type", "none")

    if not isinstance(auth_type, str):
        raise ValueError(
            "API authentication type must be a string."
        )

    auth_type = auth_type.strip().lower()

    if auth_type not in SUPPORTED_AUTH_TYPES:
        raise ValueError(
            "Unsupported API authentication type."
        )

    if auth_type == "none":
        return result_headers

    secret_env = authentication.get("secret_env")

    if (
        not isinstance(secret_env, str)
        or not _ENV_NAME_PATTERN.fullmatch(secret_env)
    ):
        raise ValueError(
            "A valid credential environment variable name is required."
        )

    secret = os.getenv(secret_env)

    if not secret:
        raise ValueError(
            "The required API credential is not configured."
        )

    if "\r" in secret or "\n" in secret:
        raise ValueError(
            "The configured API credential is invalid."
        )

    if auth_type == "bearer":
        result_headers["Authorization"] = f"Bearer {secret}"
        return result_headers

    # API-key authentication.
    header_name = authentication.get("header_name")

    if (
        not isinstance(header_name, str)
        or not _HEADER_NAME_PATTERN.fullmatch(header_name)
    ):
        raise ValueError(
            "API key authentication requires a valid HTTP header name."
        )

    result_headers[header_name] = secret

    return result_headers