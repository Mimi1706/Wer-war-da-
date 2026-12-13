"""The agent assembles and loads in this app, whatever capabilities are installed.

`assemble` fails loudly on a contribution that does not register (the agents toolkit's own tests pin
that), so loading the agent the way the SDK's CLI does is the check that the installed set assembles.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from mistralai_capabilities.agents.assembly import assemble
from mistralai_capabilities.agents.hook_chain import handles_post_agent_turn

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _probe(code: str, **env: str) -> str:
    # A fresh interpreter: the agent is built at import time, so its settings must be set before it.
    probe = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True, env={**os.environ, **env}
    )
    return probe.stdout.strip()


def test_the_sdk_cli_loads_the_agent() -> None:
    # `agents info` imports the `[tool.mistralai.agents]` entrypoint and runs the SDK's preflight
    # checks, as `agents serve`, `agents run-worker` and `agents deploy` do before they start.
    info = subprocess.run(
        [str(Path(sys.executable).parent / "agents"), "info", str(PROJECT_ROOT)],
        capture_output=True,
        text=True,
        env={**os.environ, "AGENT_NAME": "agent-info-test"},
    )
    assert info.returncode == 0, info.stdout + info.stderr
    assert "agent-info-test" in info.stdout


def test_name_and_model_come_from_the_environment() -> None:
    printed = _probe(
        "from agent.main import agent; print(agent.name, agent.model)",
        AGENT_NAME="agent-env-test",
        AGENT_MODEL="mistral-large-latest",
    )
    assert printed == "agent-env-test mistral-large-latest"


@pytest.mark.parametrize(
    ("deployment", "expected"),
    [
        ("shop-agent", "agent-shop"),
        ("-agent", "app-agent"),
        ("my.app-agent", "app-agent"),
        (f"{'a' * 60}-agent", "app-agent"),
        ("deployment-shop-me", "app-agent"),
        ("", "app-agent"),
    ],
)
def test_a_deployed_agent_is_named_after_its_deployment(
    monkeypatch: pytest.MonkeyPatch, deployment: str, expected: str
) -> None:
    # `mistral dev` relies on AGENT_NAME from the app's `.env`, which wins; this pins the default.
    from env.agents import Env

    monkeypatch.delenv("AGENT_NAME", raising=False)
    monkeypatch.setenv("DEPLOYMENT_NAME", deployment)
    assert Env(_env_file=None).agent_name == expected


def test_an_explicit_agent_name_wins_over_the_deployment(monkeypatch: pytest.MonkeyPatch) -> None:
    from env.agents import Env

    monkeypatch.setenv("AGENT_NAME", "agent-custom")
    monkeypatch.setenv("DEPLOYMENT_NAME", "shop-agent")
    assert Env(_env_file=None).agent_name == "agent-custom"


@pytest.mark.parametrize(
    ("env", "expected"),
    [
        ({"DEPLOYMENT_NAME": "shop-agent"}, "shop-worker"),
        ({"DEPLOYMENT_NAME": "shop-agent", "WORKFLOWS_DEPLOYMENT_NAME": "shop-batch"}, "shop-batch"),
        ({"DEPLOYMENT_NAME": "agent-shop"}, ""),
        ({}, ""),
    ],
)
def test_the_deployed_agent_starts_workflows_on_the_app_worker(env: dict[str, str], expected: str) -> None:
    # Mistral Apps runs the image's CMD with only DEPLOYMENT_NAME, the agent's own `<app>-agent`, while
    # the app's workflows run on its worker, `<app>-worker`: the CMD hands that to `start_workflow`.
    dockerfile = PROJECT_ROOT.parents[1] / "deploy" / "docker" / "Dockerfile.agent"
    # Relies on a single-line exec-form CMD whose setup ends at its last `exec `.
    cmd = next(line for line in dockerfile.read_text().splitlines() if line.startswith("CMD "))
    _shell, _flag, script = json.loads(cmd.removeprefix("CMD "))
    setup, _, _ = script.rpartition("exec ")
    probe = subprocess.run(
        ["sh", "-c", f'{setup}printf %s "${{WORKFLOWS_DEPLOYMENT_NAME:-}}"'],
        capture_output=True,
        text=True,
        check=True,
        env={"PATH": os.environ["PATH"], **env},
    )
    assert probe.stdout == expected


def test_post_agent_turn_has_one_route() -> None:
    # Several handlers would fold "last accept wins" on the original answer; assembly chains them.
    import agent

    assert sum(handles_post_agent_turn(hook) for hook in assemble(agent)["hooks"]) <= 1
