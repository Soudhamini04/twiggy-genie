"""Connect as a REAL MCP Streamable HTTP client, with a fresh eval account.

The optional --demo-order runs a synthetic checkout against the simulator.
It never uses a real user's account or payment.
"""
import argparse
import asyncio
from urllib.parse import urlparse
import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

EXPECTED = {
    "search_restaurants", "get_menu", "add_to_cart", "view_cart",
    "preview_order", "place_order", "track_order", "cancel_order",
}


async def checked_call(session, name, args=None):
    result = await session.call_tool(name, arguments=args or {})
    if result.isError:
        raise RuntimeError(f"{name} failed: {result.content}")
    assert result.structuredContent is not None, f"{name} missing structured output"
    return result.structuredContent


async def smoke(base_url, demo_order):
    url = base_url.rstrip("/")
    trust_env = urlparse(url).hostname not in {"127.0.0.1", "localhost", "::1"}
    async with httpx.AsyncClient(timeout=20, trust_env=trust_env) as api:
        profile = {"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500}
        response = await api.post(url + "/api/eval/token", json=profile)
        response.raise_for_status()
        token = response.json()["token"]
        async with httpx.AsyncClient(headers={"Authorization": "Bearer " + token}, timeout=30, trust_env=trust_env) as http:
            async with streamable_http_client(url + "/mcp", http_client=http) as (reader, writer, _):
                async with ClientSession(reader, writer) as session:
                    info = await session.initialize()
                    print("Connected:", info.serverInfo.name, "MCP", info.protocolVersion)
                    listed = await session.list_tools()
                    assert {tool.name for tool in listed.tools} == EXPECTED
                    for tool in listed.tools:
                        assert tool.inputSchema and tool.outputSchema
                        print("  OK", tool.name, "(typed input/output)")
                    result = await checked_call(session, "search_restaurants",
                                                {"max_total": 300, "max_eta_minutes": 30, "min_spice": 3})
                    assert result["restaurants"]
                    dish = result["restaurants"][0]["dishes"][0]
                    print("Safe match:", dish["name"], "₹" + str(dish["price"]),
                          str(dish["eta_minutes"]) + " min")
                    menu = await checked_call(session, "get_menu", {"restaurant_id": dish["restaurant_id"]})
                    assert "description" not in menu["restaurant"]
                    if demo_order:
                        blocked = await session.call_tool("add_to_cart", {"dish_id": "D0010"})
                        assert blocked.isError
                        cart = await checked_call(session, "add_to_cart", {"dish_id": dish["id"],
                                  "quantity": 1, "max_total": 300, "max_eta_minutes": 30})
                        print("Cart total:", cart["total"])
                        assert (await checked_call(session, "view_cart"))["total"] == cart["total"]
                        preview = await checked_call(session, "preview_order")
                        # Explicit --demo-order is approval for one synthetic test order.
                        placed = await checked_call(session, "place_order",
                                                   {"confirmation_id": preview["confirmation_id"]})
                        assert placed["status"] == "placed"
                        order_id = placed["order"]["order_id"]
                        order = await checked_call(session, "track_order", {"order_id": order_id})
                        print("Simulated order:", order["status"])
                        replay = await session.call_tool("place_order", {"confirmation_id": preview["confirmation_id"]})
                        assert replay.isError
                        cancelled = await checked_call(session, "cancel_order", {"order_id": order_id})
                        print("Cancelled:", cancelled["status"])
        print("MCP smoke test PASSED")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--demo-order", action="store_true")
    args = parser.parse_args()
    asyncio.run(smoke(args.url, args.demo_order))
