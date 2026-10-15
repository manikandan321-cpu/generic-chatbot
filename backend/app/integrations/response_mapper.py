
import re


_PATH_PATTERN = re.compile(
    r"[^.\[\]]+(?:\[\d+\]|\.[^.\[\]]+)*"
)


def _parse_path(path: str):
    """Parse safe dictionary-key and list-index paths."""

    if (
        not isinstance(path, str)
        or not path
        or _PATH_PATTERN.fullmatch(path) is None
    ):
        return None

    parts = []
    position = 0

    while position < len(path):
        character = path[position]

        if character == "[":
            closing = path.find("]", position + 1)

            # The regular expression has already validated the index.
            parts.append(
                int(path[position + 1:closing])
            )
            position = closing + 1

        elif character == ".":
            position += 1

        else:
            start = position

            while (
                position < len(path)
                and path[position] not in ".[]"
            ):
                position += 1

            parts.append(path[start:position])

    return parts


def get_value(data, path: str):
    """
    Read a value from a nested API response.

    Examples:
        products[0].title
        product.details.brand

    Return None when the path is invalid or the value is missing.
    """

    parts = _parse_path(path)

    if parts is None:
        return None

    current = data

    for part in parts:
        if isinstance(part, int):
            if not isinstance(current, list):
                return None

            if part >= len(current):
                return None

            current = current[part]

        elif isinstance(current, dict):
            if part not in current:
                return None

            current = current[part]

        else:
            return None

    return current


def map_response(data, mapping: dict):
    """
    Map a JSON API response into the chatbot's standard format.

    Mapping values can be:
      - A string containing a nested response path.
      - A dictionary containing a configured static 'value'.
    """

    if not isinstance(data, (dict, list)):
        raise ValueError(
            "The API response must be a JSON object or array."
        )

    if not isinstance(mapping, dict):
        raise ValueError(
            "The response mapping configuration must be an object."
        )

    result = {}

    for target_field, source in mapping.items():
        if not isinstance(target_field, str) or not target_field.strip():
            raise ValueError(
                "Response mapping field names must be non-empty strings."
            )

        if isinstance(source, dict):
            if "value" not in source:
                raise ValueError(
                    f"Static mapping for '{target_field}' "
                    "must contain a 'value' field."
                )

            result[target_field] = source["value"]

        elif isinstance(source, str):
            if _parse_path(source) is None:
                raise ValueError(
                    f"Invalid response path for '{target_field}'."
                )

            result[target_field] = get_value(data, source)

        else:
            raise ValueError(
                f"Invalid mapping definition for '{target_field}'."
            )

    return result