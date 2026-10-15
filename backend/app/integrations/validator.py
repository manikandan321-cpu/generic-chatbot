
import math


def validate_required_fields(
    data: dict,
    required_fields: list[str],
):
    """
    Check that required fields exist and contain values.
    """

    if not isinstance(data, dict):
        return {
            "valid": False,
            "error": "invalid_data",
            "message": "The API data must be an object.",
        }

    for field in required_fields:
        value = data.get(field)

        if value is None:
            return {
                "valid": False,
                "error": "required_field_missing",
                "message": (
                    f"Required field '{field}' "
                    "is missing from the API data."
                ),
            }

    return {
        "valid": True,
    }


def validate_numeric_field(
    data: dict,
    field: str,
):
    """
    Validate that a field contains a finite,
    non-negative numeric value.

    Reject Booleans, negative values, NaN,
    infinity, and non-numeric data.
    """

    if not isinstance(data, dict):
        return {
            "valid": False,
            "error": "invalid_data",
            "message": "The API data must be an object.",
        }

    value = data.get(field)

    if value is None:
        return {
            "valid": False,
            "error": "required_field_missing",
            "message": (
                f"Required field '{field}' "
                "is missing from the API data."
            ),
        }

    # Python treats True and False as integers.
    # They must not be accepted as price or stock data.
    if isinstance(value, bool):
        return {
            "valid": False,
            "error": "invalid_field_type",
            "message": (
                f"Field '{field}' must contain "
                "a numeric value, not a Boolean."
            ),
        }

    try:
        numeric_value = float(value)
    except (TypeError, ValueError, OverflowError):
        return {
            "valid": False,
            "error": "invalid_field_type",
            "message": (
                f"Field '{field}' must contain "
                "a numeric value."
            ),
        }

    if not math.isfinite(numeric_value):
        return {
            "valid": False,
            "error": "invalid_field_value",
            "message": (
                f"Field '{field}' must contain "
                "a finite numeric value."
            ),
        }

    if numeric_value < 0:
        return {
            "valid": False,
            "error": "invalid_field_value",
            "message": (
                f"Field '{field}' cannot be negative."
            ),
        }

    return {
        "valid": True,
    }