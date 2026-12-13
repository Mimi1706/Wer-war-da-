"""Hook contributions merged into the app agent.

Each installed capability that contributes a lifecycle hook vendors one ``<hook>.py`` module here
exposing a single module-level ``hook: agents.Hook`` (stateless only -- the SDK rejects stateful
``agents.State`` hooks; one file per hook); ``mistralai_capabilities.agents.assembly`` merges them
into the app agent's fields. See ``mistralai_capabilities.agents.assembly`` for the
full contract.

Each stage runs the hooks in module-name order, except ``post_agent_turn``: several handlers are
chained (each sees the earlier replacements) in their class's ``post_agent_turn_order`` -- answer
shapers keep the default, a gate judging the final answer declares ``SAFETY`` to run last (see
``mistralai_capabilities.agents.hook_chain``).
"""
