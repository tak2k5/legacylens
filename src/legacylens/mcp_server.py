"""MCP server: the agent's code-reading tools for any MCP client (Claude Code, VS Code Copilot, Cursor).

The same static analysis the LegacyLens agent uses, with no LLM on this side: the client's own model does the
reasoning, and `check_citation` lets it verify a `program:start-end` claim before showing it. Run with `make mcp`
(stdio). Needs the optional dependency: pip install -e ".[mcp]".
"""

from __future__ import annotations

import functools
import json

from .citations import verify
from .index import Index
from .schema import Citation
from .tools import Toolbox

INSTRUCTIONS = (
    "Tools over an indexed COBOL code base (programs, copybooks, JCL). Start with list_programs, then "
    "program_outline; read code with read_paragraph or read_lines. Cite answers as PROGRAM:start-end and run "
    "check_citation on each citation before giving it."
)


def build_server(index: Index):
    from mcp.server.mcpserver import MCPServer

    tb = Toolbox(index)
    server = MCPServer("legacylens", instructions=INSTRUCTIONS)
    for spec in tb.specs():
        name = spec["function"]["name"]
        server.add_tool(_tool(tb, name), name=name, description=spec["function"]["description"])

    def list_programs() -> str:
        """Every program with its kind (batch or online) and what its header comment says it does."""
        return tb.program_catalogue()

    def check_citation(program: str, start_line: int, end_line: int) -> str:
        """Check a citation PROGRAM:start-end: the lines exist, are code and not comments, and span at most 60 lines."""
        return json.dumps(verify(Citation(program=program, start_line=start_line, end_line=end_line), index))

    server.add_tool(list_programs, name="list_programs")
    server.add_tool(check_citation, name="check_citation")
    return server


def _tool(tb: Toolbox, name: str):
    """Calls Toolbox.call, which turns bad input into an ERROR string, but shows the method's typed parameters."""

    @functools.wraps(getattr(tb, name))
    def tool(**kwargs) -> str:
        return tb.call(name, kwargs)

    return tool


def serve(index: Index) -> None:
    build_server(index).run("stdio")
