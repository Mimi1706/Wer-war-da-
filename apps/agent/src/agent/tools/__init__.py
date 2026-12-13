"""Tool contributions merged into the app agent.

Each installed capability that contributes a model-callable tool vendors one ``<tool>.py`` module
here exposing a single module-level ``tool: agents.PythonTool`` (an ``@agents.tool``) (one file per tool);
``mistralai_capabilities.agents.assembly`` merges them into the app agent's fields.
See ``mistralai_capabilities.agents.assembly`` for the full contract.
"""
