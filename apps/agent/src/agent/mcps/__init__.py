"""Remote MCP-server contributions merged into the app agent.

Each installed capability that contributes a remote HTTP MCP server vendors one ``<name>.py`` module
here exposing a single module-level ``mcp: agents.RemoteMCP`` (keyed by the module/file name -- one file per server);
``mistralai_capabilities.agents.assembly`` merges them into the app agent's fields.
See ``mistralai_capabilities.agents.assembly`` for the full contract.
"""
