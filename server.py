import os
from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
from starlette.responses import JSONResponse

mcp = FastMCP(
    "SCM AI Manager",
    host="0.0.0.0",
    port=int(os.environ.get("PORT", "10000")),
    stateless_http=True,
    json_response=True
)

@mcp.tool(
    annotations=ToolAnnotations(readOnlyHint=True)
)
def check_connection() -> dict:
    """Check SCM MCP server connectivity."""
    return {
        "system": "SCM AI Manager",
        "status": "connected",
        "mode": "sandbox",
        "sapo_connected": False
    }

@mcp.tool(
    annotations=ToolAnnotations(
        readOnlyHint=False,
        destructiveHint=False,
        idempotentHint=True,
        openWorldHint=False
    )
)
def test_product_action() -> dict:
    """Simulate creating a product without modifying Sapo."""
    return {
        "status": "success",
        "simulation": True,
        "product": "SCM Test Product",
        "inventory": 10,
        "weight_grams": 200
    }

@mcp.custom_route("/health", methods=["GET"])
async def health(request):
    return JSONResponse({"status": "ok"})

if __name__ == "__main__":
    mcp.run(transport="streamable-http")
