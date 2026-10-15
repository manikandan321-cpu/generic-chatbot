from app.config.application import APPLICATION_CONFIG
from app.integrations.api_client import call_api
from app.integrations.response_mapper import map_response
from app.integrations.validator import (
    validate_numeric_field,
    validate_required_fields,
)


def _get_product_data(
    product_name: str,
    capability: str,
):
    """
    Get product data using the API configured
    for the requested capability.
    """

    api_endpoints = APPLICATION_CONFIG.get(
        "api_endpoints",
        {},
    )

    endpoint_config = api_endpoints.get(
        capability,
    )

    if not endpoint_config:
        return {
            "success": False,
            "error": "capability_not_configured",
            "message": (
                f"No API endpoint is configured for "
                f"the capability '{capability}'."
            ),
        }

    # Call the configured API.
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
                "Live product information could not "
                "be retrieved right now."
            ),
        }

    # Get the response mapping configured
    # by the host application's developer.
    mapping = endpoint_config.get(
        "response_mapping",
        {},
    )

    # Convert the application's raw API response
    # into our standard internal format.
    mapped_data = map_response(
        raw_data,
        mapping,
    )

    # The API worked, but the requested product
    # was not found.
    if not mapped_data.get("product"):
        return {
            "success": False,
            "error": "product_not_found",
            "message": (
                f"Product '{product_name}' "
                "was not found."
            ),
        }

    # Validate that our standard product data
    # contains the required fields.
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


def get_product_price(product_name: str):
    """
    Read-only tool.

    Gets product price using the configured API,
    response mapping, and data validation.
    """

    product = _get_product_data(
        product_name,
        "product_price",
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


def check_product_stock(product_name: str):
    """
    Read-only tool.

    Gets product stock using the configured API,
    response mapping, and data validation.
    """

    product = _get_product_data(
        product_name,
        "product_stock",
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

    stock = float(
        product["stock"]
    )

    return {
        "found": True,
        "product": product["product"],
        "stock": int(stock),
        "in_stock": stock > 0,
    }