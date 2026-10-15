
import pytest

from app.integrations.response_mapper import (
    get_value,
    map_response,
)


def test_get_value_from_nested_list():
    data = {
        "products": [
            {"title": "Apple", "price": 1.99}
        ]
    }

    assert get_value(data, "products[0].title") == "Apple"


def test_get_value_from_nested_dictionary():
    data = {
        "product": {
            "details": {
                "brand": "Example Brand"
            }
        }
    }

    assert (
        get_value(data, "product.details.brand")
        == "Example Brand"
    )


def test_missing_key_returns_none():
    data = {"product": {"title": "Apple"}}

    assert get_value(data, "product.price") is None


def test_out_of_range_list_index_returns_none():
    data = {"products": [{"title": "Apple"}]}

    assert get_value(data, "products[5].title") is None


def test_invalid_list_index_returns_none():
    data = {"products": [{"title": "Apple"}]}

    assert get_value(data, "products[invalid].title") is None


def test_traversing_into_scalar_returns_none():
    data = {"product": "Apple"}

    assert get_value(data, "product.title") is None


def test_map_response_maps_dynamic_and_static_values():
    data = {
        "products": [
            {
                "title": "Apple",
                "price": 1.99,
                "stock": 8,
            }
        ]
    }

    mapping = {
        "product": "products[0].title",
        "price": "products[0].price",
        "stock": "products[0].stock",
        "currency": {"value": "USD"},
        "unit": {"value": "item"},
    }

    result = map_response(data, mapping)

    assert result == {
        "product": "Apple",
        "price": 1.99,
        "stock": 8,
        "currency": "USD",
        "unit": "item",
    }


def test_missing_mapped_value_is_none_not_invented():
    data = {
        "products": [
            {"title": "Apple"}
        ]
    }

    mapping = {
        "product": "products[0].title",
        "price": "products[0].price",
    }

    result = map_response(data, mapping)

    assert result["product"] == "Apple"
    assert result["price"] is None


def test_invalid_path_returns_none():
    data = {"products": [{"title": "Apple"}]}

    assert get_value(data, "products..title") is None


def test_non_string_path_returns_none():
    data = {"product": {"title": "Apple"}}

    assert get_value(data, None) is None


def test_rejects_invalid_mapping_configuration():
    with pytest.raises(ValueError, match="mapping configuration"):
        map_response(
            {"title": "Apple"},
            ["title"],
        )


def test_rejects_static_mapping_without_value():
    with pytest.raises(ValueError, match="must contain a 'value'"):
        map_response(
            {"title": "Apple"},
            {"product": {"source": "title"}},
        )