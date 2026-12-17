import os
import httpx
from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
from starlette.responses import JSONResponse

SHOP = "https://scmgroup.mysapo.net"
API_KEY = os.environ.get("SAPO_API_KEY", "")
API_SECRET = os.environ.get("SAPO_API_SECRET", "")

mcp = FastMCP(
    "SCM AI Manager",
    host="0.0.0.0",
    port=int(os.environ.get("PORT", "10000")),
    stateless_http=True,
    json_response=True
)

def probe(path, expected_key):
    if not API_KEY or not API_SECRET:
        return "missing_credentials"

    try:
        with httpx.Client(
            auth=(API_KEY, API_SECRET),
            timeout=10,
            follow_redirects=False
        ) as client:
            response = client.get(SHOP + path)

        if response.status_code != 200:
            return f"HTTP_{response.status_code}"

        if expected_key not in response.json():
            return "unexpected_response"

        return "ok"

    except Exception:
        return "connection_error"


status = {
    "products": "not_checked",
    "themes": "not_checked"
}


@mcp.tool(
    annotations=ToolAnnotations(readOnlyHint=True)
)
def check_connection() -> dict:
    """Check SCM Manager and real Sapo API connection."""
    return {
        "system": "SCM AI Manager",
        "status": "connected",
        "mode": "live_connection_test",
        "sapo_connected": all(
            v == "ok" for v in status.values()
        ),
        "checks": status.copy(),
        "write_enabled": False
    }


@mcp.custom_route("/health", methods=["GET"])
async def health(request):
    return JSONResponse({"status": "ok"})


if __name__ == "__main__":
    status["products"] = probe(
        "/admin/products.json?limit=1", "products"
    )
    status["themes"] = probe(
        "/admin/themes.json", "themes"
    )
    print("Sapo connection checks:", status, flush=True)
    mcp.run(transport="streamable-http")
