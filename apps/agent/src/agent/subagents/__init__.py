"""Subagent contributions merged into the app agent.

Each installed capability that contributes a child agent vendors one ``<name>.py`` module here
exposing a single module-level ``subagent: agents.Subagent`` (one file per subagent, unique by
``Subagent.name``); the model spawns it through the SDK's built-in ``spawn`` tool. A module may set
``subagent = None`` to opt out. See ``mistralai_capabilities.agents.assembly`` for the full contract.
"""
