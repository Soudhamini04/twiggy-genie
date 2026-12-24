"""Every Genie tool call is an actual MCP Streamable HTTP request."""
from contextlib import asynccontextmanager
import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


class MCPToolFailure(Exception):
    pass


@asynccontextmanager
async def connect(url, token):
    # Internal origin is server-configured, never provided by user/model.
    async with httpx.AsyncClient(headers={"Authorization":"Bearer "+token}, timeout=30,
                                 trust_env=False) as http:
        async with streamable_http_client(url,http_client=http) as (reader,writer,_):
            async with ClientSession(reader,writer) as session:
                await session.initialize()
                yield session


async def invoke(session, name, args):
    result=await session.call_tool(name,args)
    if result.isError:
        # SDK wraps structured commerce errors in text. No raw exception/secret to UI.
        content=" ".join(getattr(c,"text","") for c in result.content)
        raise MCPToolFailure(content[:600])
    if result.structuredContent is None:
        raise MCPToolFailure("Tool did not return structured data")
    return result.structuredContent
