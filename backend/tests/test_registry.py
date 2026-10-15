import pytest

from app.config.application import APPLICATION_CONFIG
from app.tools import registry


# Explicit test configuration.
# Production code must receive configuration from the active application.
TEST_APPLICATION_CAPABILITIES = APPLICATION_CONFIG["capabilities"]
TEST_API_ENDPOINTS = APPLICATION_CONFIG["api_endpoints"]


def test_only_api_backed_tools_are_exposed():
    capabilities = {
        "product_price": {"sources": ["api"]},
        "product_stock": {"sources": ["knowledge"]},
        "product_information": {"sources": ["knowledge"]},
    }

    tools = registry.get_available_tools(
        capabilities,
        {
            "product_price": TEST_API_ENDPOINTS["product_price"],
        },
    )

    assert {
        item["function"]["name"] for item in tools
    } == {"get_product_price"}


def test_unknown_capabilities_expose_no_tools():
    assert registry.get_available_tools({
        "unrelated_capability": {"sources": ["api"]},
    }) == []


def test_no_tools_are_exposed_when_permission_is_denied(
    monkeypatch,
):
    monkeypatch.setattr(
        registry,
        "is_operation_allowed",
        lambda operation: False,
    )

    assert registry.get_available_tools(
        TEST_APPLICATION_CAPABILITIES,
        TEST_API_ENDPOINTS,
    ) == []


def test_unknown_tool_cannot_be_executed():
    with pytest.raises(ValueError, match="Unknown tool"):
        registry.execute_tool("unknown_tool", {})


def test_execution_is_denied_when_permission_is_revoked(
    monkeypatch,
):
    monkeypatch.setattr(
        registry,
        "is_operation_allowed",
        lambda operation: False,
    )

    with pytest.raises(PermissionError, match="not allowed"):
        registry.execute_tool(
            "get_product_price",
            {"product_name": "apple"},
        )


def test_registered_tool_receives_arguments(monkeypatch):
    def fake_price_lookup(product_name, api_endpoints=None):
        return {
            "found": True,
            "product": product_name,
            "price": 12.5,
        }

    monkeypatch.setitem(
        registry.TOOL_REGISTRY["get_product_price"],
        "implementation",
        fake_price_lookup,
    )

    monkeypatch.setattr(
        registry,
        "is_operation_allowed",
        lambda operation: operation == "read",
    )

    result = registry.execute_tool(
        "get_product_price",
        {"product_name": "apple"},
        capabilities=TEST_APPLICATION_CAPABILITIES,
        api_endpoints=TEST_API_ENDPOINTS,
        allow_read_only_apis=True,
    )

    assert result == {
        "found": True,
        "product": "apple",
        "price": 12.5,
    }


def test_rejects_missing_required_argument():
    with pytest.raises(ValueError, match="Required argument"):
        registry.execute_tool(
            "get_product_price",
            {},
            capabilities=TEST_APPLICATION_CAPABILITIES,
            api_endpoints=TEST_API_ENDPOINTS,
        )


def test_rejects_unexpected_argument():
    with pytest.raises(ValueError, match="Unexpected argument"):
        registry.execute_tool(
            "get_product_price",
            {
                "product_name": "apple",
                "admin": True,
            },
            capabilities=TEST_APPLICATION_CAPABILITIES,
            api_endpoints=TEST_API_ENDPOINTS,
        )


def test_rejects_empty_product_name():
    with pytest.raises(ValueError, match="too short"):
        registry.execute_tool(
            "get_product_price",
            {"product_name": "   "},
            capabilities=TEST_APPLICATION_CAPABILITIES,
            api_endpoints=TEST_API_ENDPOINTS,
        )


def test_rejects_non_string_product_name():
    with pytest.raises(ValueError, match="must be a string"):
        registry.execute_tool(
            "get_product_price",
            {"product_name": 123},
            capabilities=TEST_APPLICATION_CAPABILITIES,
            api_endpoints=TEST_API_ENDPOINTS,
        )


def test_rejects_oversized_product_name():
    with pytest.raises(ValueError, match="too long"):
        registry.execute_tool(
            "get_product_price",
            {"product_name": "a" * 201},
            capabilities=TEST_APPLICATION_CAPABILITIES,
            api_endpoints=TEST_API_ENDPOINTS,
        )


def test_rejects_tool_for_disabled_capability():
    with pytest.raises(
        PermissionError,
        match="not enabled",
    ):
        registry.execute_tool(
            "get_product_price",
            {"product_name": "apple"},
            capabilities={},
            api_endpoints={},
        )


def test_rejects_capability_without_api_source():
    with pytest.raises(
        PermissionError,
        match="not enabled",
    ):
        registry.execute_tool(
            "get_product_price",
            {"product_name": "apple"},
            capabilities={
                "product_price": {"sources": ["knowledge"]}
            },
            api_endpoints=TEST_API_ENDPOINTS,
        )


def test_rejects_endpoint_with_write_method():
    endpoints = dict(TEST_API_ENDPOINTS)
    endpoints["product_price"] = {
        **TEST_API_ENDPOINTS["product_price"],
        "method": "POST",
    }

    with pytest.raises(
        PermissionError,
        match="not enabled",
    ):
        registry.execute_tool(
            "get_product_price",
            {"product_name": "apple"},
            capabilities=TEST_APPLICATION_CAPABILITIES,
            api_endpoints=endpoints,
        )


def make_dynamic_api_config(
    *,
    access_type="public",
    method="GET",
    operation="read",
    authentication=None,
):
    """Build a sample dynamically configured integration for tests."""

    capabilities = {
        "demo_todo_lookup": {
            "sources": ["api"],
            "description": "Read the configured demo todo.",
        }
    }

    endpoint = {
        "url": "https://api.example.test/todos/1",
        "method": method,
        "operation": operation,
        "access_type": access_type,
        "authentication": (
            authentication
            if authentication is not None
            else {"type": "none"}
        ),
    }

    return capabilities, {"demo_todo_lookup": endpoint}


def test_dynamic_public_get_tool_is_exposed():
    capabilities, endpoints = make_dynamic_api_config()

    tools = registry.get_available_tools(
        capabilities,
        endpoints,
    )

    assert [
        item["function"]["name"] for item in tools
    ] == ["read_demo_todo_lookup"]


def test_dynamic_public_get_tool_executes_through_api_client(
    monkeypatch,
):
    capabilities, endpoints = make_dynamic_api_config()
    captured = {}

    def fake_call_api(endpoint_config, parameters):
        captured["endpoint"] = endpoint_config
        captured["parameters"] = parameters

        return {
            "userId": 1,
            "id": 1,
            "title": "delectus aut autem",
            "completed": False,
        }

    monkeypatch.setattr(
        registry,
        "call_api",
        fake_call_api,
    )

    monkeypatch.setattr(
        registry,
        "is_operation_allowed",
        lambda operation: operation == "read",
    )

    result = registry.execute_tool(
        "read_demo_todo_lookup",
        {},
        capabilities,
        endpoints,
        allow_read_only_apis=True,
    )

    assert result["title"] == "delectus aut autem"
    assert result["completed"] is False
    assert captured["endpoint"] == endpoints["demo_todo_lookup"]
    assert captured["parameters"] == {}


def test_dynamic_authenticated_integration_is_not_exposed():
    capabilities, endpoints = make_dynamic_api_config(
        access_type="authenticated",
    )

    assert registry.get_available_tools(
        capabilities,
        endpoints,
    ) == []

    with pytest.raises(ValueError, match="Unknown tool"):
        registry.execute_tool(
            "read_demo_todo_lookup",
            {},
            capabilities,
            endpoints,
        )


def test_dynamic_write_endpoint_is_not_exposed():
    capabilities, endpoints = make_dynamic_api_config(
        method="POST",
        operation="write",
    )

    assert registry.get_available_tools(
        capabilities,
        endpoints,
    ) == []

    with pytest.raises(ValueError, match="Unknown tool"):
        registry.execute_tool(
            "read_demo_todo_lookup",
            {},
            capabilities,
            endpoints,
        )


def test_dynamic_tool_execution_respects_read_permission(
    monkeypatch,
):
    capabilities, endpoints = make_dynamic_api_config()

    def unexpected_api_call(*args, **kwargs):
        pytest.fail("API execution must be blocked by permissions")

    monkeypatch.setattr(
        registry,
        "call_api",
        unexpected_api_call,
    )

    monkeypatch.setattr(
        registry,
        "is_operation_allowed",
        lambda operation: False,
    )

    with pytest.raises(PermissionError, match="not allowed"):
        registry.execute_tool(
            "read_demo_todo_lookup",
            {},
            capabilities,
            endpoints,
        )


def test_dynamic_tool_exposes_and_executes_path_parameters(
    monkeypatch,
):
    capabilities, endpoints = make_dynamic_api_config()

    endpoints["demo_todo_lookup"]["url"] = (
        "https://api.example.test/todos/{todo_id}"
    )
    endpoints["demo_todo_lookup"]["path_params"] = {
        "todo_id": "{todo_id}",
    }

    tools = registry.get_available_tools(
        capabilities,
        endpoints,
    )

    tool = next(
        item
        for item in tools
        if item["function"]["name"] == "read_demo_todo_lookup"
    )

    schema = tool["function"]["parameters"]

    assert schema["required"] == ["todo_id"]
    assert schema["properties"]["todo_id"]["type"] == "string"

    captured = {}

    def fake_call_api(endpoint_config, parameters):
        captured["endpoint"] = endpoint_config
        captured["parameters"] = parameters
        return {
            "id": 1,
            "title": "delectus aut autem",
        }

    monkeypatch.setattr(registry, "call_api", fake_call_api)
    monkeypatch.setattr(
        registry,
        "is_operation_allowed",
        lambda operation: operation == "read",
    )

    result = registry.execute_tool(
        "read_demo_todo_lookup",
        {"todo_id": "1"},
        capabilities,
        endpoints,
        allow_read_only_apis=True,
    )

    assert result["id"] == 1
    assert result["title"] == "delectus aut autem"
    assert captured["parameters"] == {"todo_id": "1"}
    assert captured["endpoint"]["path_params"] == {
        "todo_id": "{todo_id}",
    }


def test_dynamic_api_execution_is_blocked_when_permission_is_disabled(
    monkeypatch,
):
    capabilities, endpoints = make_dynamic_api_config()
    api_called = False

    def fake_call_api(endpoint_config, parameters):
        nonlocal api_called
        api_called = True
        raise AssertionError(
            "API must not be called when permission is disabled."
        )

    monkeypatch.setattr(
        registry,
        "call_api",
        fake_call_api,
    )

    monkeypatch.setattr(
        registry,
        "is_operation_allowed",
        lambda operation: operation == "read",
    )

    result = registry.execute_tool(
        "read_demo_todo_lookup",
        {},
        capabilities,
        endpoints,
        allow_read_only_apis=False,
    )

    assert result["error"] == "permission_denied"
    assert api_called is False


def test_registered_api_tool_uses_published_endpoint(
    monkeypatch,
):
    captured = {}

    def fake_price_lookup(product_name, api_endpoints=None):
        captured["product_name"] = product_name
        captured["api_endpoints"] = api_endpoints

        return {
            "found": True,
            "product": product_name,
            "price": 25.0,
        }

    monkeypatch.setitem(
        registry.TOOL_REGISTRY["get_product_price"],
        "implementation",
        fake_price_lookup,
    )

    monkeypatch.setattr(
        registry,
        "is_operation_allowed",
        lambda operation: operation == "read",
    )

    published_endpoints = {
        **TEST_API_ENDPOINTS,
        "product_price": {
            **TEST_API_ENDPOINTS["product_price"],
            "url": "https://partner.example/catalog",
        },
    }

    result = registry.execute_tool(
        "get_product_price",
        {"product_name": "apple"},
        capabilities=TEST_APPLICATION_CAPABILITIES,
        api_endpoints=published_endpoints,
        allow_read_only_apis=True,
    )

    assert result["found"] is True
    assert captured["product_name"] == "apple"
    assert captured["api_endpoints"] is published_endpoints


def test_missing_configuration_does_not_use_demo_defaults():
    assert registry.get_available_tools(
        TEST_APPLICATION_CAPABILITIES
    ) == []

    with pytest.raises(PermissionError, match="not enabled"):
        registry.execute_tool(
            "get_product_price",
            {"product_name": "apple"},
        )

def test_registered_tool_is_denied_when_api_permission_is_disabled(
    monkeypatch,
):
    called = False

    def fake_price_lookup(product_name, api_endpoints=None):
        nonlocal called
        called = True
        return {
            "found": True,
            "product": product_name,
            "price": 12.5,
        }

    monkeypatch.setitem(
        registry.TOOL_REGISTRY["get_product_price"],
        "implementation",
        fake_price_lookup,
    )

    monkeypatch.setattr(
        registry,
        "is_operation_allowed",
        lambda operation: operation == "read",
    )

    result = registry.execute_tool(
        "get_product_price",
        {"product_name": "apple"},
        capabilities=TEST_APPLICATION_CAPABILITIES,
        api_endpoints=TEST_API_ENDPOINTS,
        allow_read_only_apis=False,
    )

    assert result["error"] == "permission_denied"
    assert called is False