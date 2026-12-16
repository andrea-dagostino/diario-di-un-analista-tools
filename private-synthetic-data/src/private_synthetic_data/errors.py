"""Expected errors: the message reaches the agent, which can fix the call. Messages never contain seed text."""

from mcp.server.mcpserver.exceptions import ToolError


class SynthError(ToolError):
    """A problem the agent can understand and fix (path outside the folder, Ollama not running, unknown column)."""
