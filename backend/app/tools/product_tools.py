from app.integrations.api_client import call_api
from app.integrations.response_mapper import map_response
from app.integrations.validator import (
    validate_numeric_field,
    validate_required_fields,
)


def _get_product_data(
    product_name: str,
    capability: str,
    api_endpoints: dict | None = None,
):
    """
    Get product data using the supplied application's API configuration.

    The active application's API endpoints must be provided by the caller.
    No application-specific configuration is loaded from this module.
    """

    if not isinstance(api_endpoints, dict):
        api_endpoints = {}

    endpoint_config = api_endpoints.get(capability)

    if not endpoint_config:
        return {
            "success": False,
            "error": "capability_not_configured",
            "message": (
                f"No API endpoint is configured for "
                f"the capability '{capability}'."
            ),
        }

    # Call the API configured for the active application.
    try:
        raw_data = call_api(
            endpoint_config,
            {
                "product_name": product_name,
            },
        )

    except ValueError:
        return {
            "success": False,
            "error": "live_data_unavailable",
            "message": (
                "Live product information could "
                "not be retrieved right now."
            ),
        }

    # Get the response mapping configured by the host application.
    mapping = endpoint_config.get(
        "response_mapping",
        {},
    )

    # Convert the application's API response into our standard format.
    mapped_data = map_response(
        raw_data,
        mapping,
    )

    # The API worked, but the requested product was not found.
    if not mapped_data.get("product"):
        return {
            "success": False,
            "error": "product_not_found",
            "message": (
                f"Product '{product_name}' "
                "was not found."
            ),
        }

    # Validate that the response contains the required fields.
    required_fields = validate_required_fields(
        mapped_data,
        [
            "product",
        ],
    )

    if not required_fields["valid"]:
        return {
            "success": False,
            **required_fields,
        }

    return {
        "success": True,
        **mapped_data,
    }


def get_product_price(
    product_name: str,
    api_endpoints: dict | None = None,
):
    """
    Read-only tool.

    Gets product pricing using the supplied application API,
    its response mapping, and data validation.
    """

    product = _get_product_data(
        product_name,
        "product_price",
        api_endpoints,
    )

    if not product["success"]:
        return product

    # Price is required for this tool.
    price_validation = validate_numeric_field(
        product,
        "price",
    )

    if not price_validation["valid"]:
        return {
            "success": False,
            "error": "invalid_api_data",
            "message": (
                "The application API returned "
                "invalid price data."
            ),
        }

    result = {
        "found": True,
        "product": product["product"],
        "price": product["price"],
    }

    if product.get("currency") is not None:
        result["currency"] = product["currency"]

    if product.get("unit") is not None:
        result["unit"] = product["unit"]

    return result


def check_product_stock(
    product_name: str,
    api_endpoints: dict | None = None,
):
    """
    Read-only tool.

    Gets product stock using the supplied application API,
    its response mapping, and data validation.
    """

    product = _get_product_data(
        product_name,
        "product_stock",
        api_endpoints,
    )

    if not product["success"]:
        return product

    # Stock is required for this tool.
    stock_validation = validate_numeric_field(
        product,
        "stock",
    )

    if not stock_validation["valid"]:
        return {
            "success": False,
            "error": "invalid_api_data",
            "message": (
                "The application API returned "
                "invalid stock data."
            ),
        }

    stock = float(product["stock"])

    return {
        "found": True,
        "product": product["product"],
        "stock": int(stock),
        "in_stock": stock > 0,
    }