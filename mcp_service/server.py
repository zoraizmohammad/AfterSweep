"""AfterSweep's Streamable HTTP endpoint."""

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings


HOSTS = ["mcp:8001", "localhost:8001", "127.0.0.1:8001"]
server = FastMCP(
    "AfterSweep",
    host="0.0.0.0",
    port=8001,
    log_level="WARNING",  # The SDK logs session IDs at INFO.
    streamable_http_path="/mcp",
    transport_security=TransportSecuritySettings(
        allowed_hosts=HOSTS,
        allowed_origins=[f"http://{host}" for host in HOSTS],
    ),
)


if __name__ == "__main__":
    server.run(transport="streamable-http")
