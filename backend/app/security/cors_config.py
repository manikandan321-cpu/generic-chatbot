
import os
from urllib.parse import urlsplit


LOCAL_DEVELOPMENT_ORIGINS = (
    "http://localhost:5173",
    "http://127.0.0.1:5173",
)


def get_cors_origins() -> list[str]:
    """
    Load explicitly allowed browser origins.

    Development uses the local Vite origins.
    Production must provide CORS_ALLOWED_ORIGINS as a
    comma-separated list of exact HTTPS origins.
    """

    environment = os.getenv(
        "APP_ENV",
        "development",
    ).strip().lower()

    configured_origins = os.getenv(
        "CORS_ALLOWED_ORIGINS",
        "",
    ).strip()

    if not configured_origins:
        if environment == "production":
            raise RuntimeError(
                "CORS_ALLOWED_ORIGINS must be configured "
                "in production."
            )

        return list(LOCAL_DEVELOPMENT_ORIGINS)

    origins = [
        origin.strip()
        for origin in configured_origins.split(",")
        if origin.strip()
    ]

    if not origins:
        raise RuntimeError(
            "CORS_ALLOWED_ORIGINS contains no valid origins."
        )

    validated_origins = []

    for origin in origins:
        if origin == "*" or any(
            character.isspace() for character in origin
        ):
            raise RuntimeError(
                "CORS origins must be explicit URLs without wildcards "
                "or whitespace."
            )

        try:
            parsed = urlsplit(origin)
            hostname = parsed.hostname

            # Accessing port also detects malformed port values.
            parsed.port
        except ValueError as exc:
            raise RuntimeError(
                f"Invalid CORS origin: {origin!r}"
            ) from exc

        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.netloc
            or not hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.path
            or parsed.query
            or parsed.fragment
        ):
            raise RuntimeError(
                f"CORS entries must be exact origins: {origin!r}"
            )

        if (
            environment == "production"
            and parsed.scheme != "https"
        ):
            raise RuntimeError(
                "Production CORS origins must use HTTPS."
            )

        validated_origins.append(origin)

    if len(set(validated_origins)) != len(validated_origins):
        raise RuntimeError(
            "CORS_ALLOWED_ORIGINS contains duplicate origins."
        )

    return validated_origins