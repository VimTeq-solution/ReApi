"""First-run onboarding / doctor checks for the GUI shell and CLI."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

from .chrome_mcp import check_auto_connect
from .config import ConfigManager
from .local_llm import uses_local_opencode

DOCTOR_SCHEMA_VERSION = 1

SDK_ENV_VARS: dict[str, str] = {
    "claude": "ANTHROPIC_API_KEY",
    "opencode": "OPENCODE_API_KEY",
    "copilot": "GITHUB_COPILOT_TOKEN",
    "cursor": "CURSOR_API_KEY",
}

CHROME_SETUP_STEPS: tuple[dict[str, str], ...] = (
    {
        "id": "open",
        "title": "Open Chrome’s remote debugging page",
        "detail": "In Google Chrome, go to chrome://inspect/#remote-debugging",
    },
    {
        "id": "enable",
        "title": "Allow remote debugging",
        "detail": 'Turn on “Allow remote debugging for this browser instance” (Enable auto-connect).',
    },
    {
        "id": "wait",
        "title": "Wait for the local server",
        "detail": "You should see “Server running at: 127.0.0.1:####” — not “starting…”.",
    },
    {
        "id": "prompt",
        "title": "Accept the connection prompt",
        "detail": "When rae or an agent connects, accept Chrome’s permission dialog.",
    },
    {
        "id": "keep_open",
        "title": "Keep Chrome open",
        "detail": "Headed chrome-mcp attaches to this Chrome. Closing it drops the session.",
    },
)


def chrome_setup_guide() -> dict[str, Any]:
    return {
        "url": "chrome://inspect/#remote-debugging",
        "min_chrome_version": 146,
        "steps": [dict(s) for s in CHROME_SETUP_STEPS],
    }


def is_onboarding_complete(config: ConfigManager) -> bool:
    return bool(config.get("onboarding_complete"))


def mark_onboarding_complete(config: ConfigManager) -> None:
    config.set("onboarding_complete", True)


def reset_onboarding(config: ConfigManager) -> None:
    """Clear the desktop/CLI first-run flag so the wizard runs again."""
    config.set("onboarding_complete", False)


def _check(name: str, status: str, message: str) -> dict[str, str]:
    return {"name": name, "status": status, "message": message}


def build_doctor_report(
    config: ConfigManager,
    *,
    headless: bool = False,
    strict_auth: bool = False,
) -> dict[str, Any]:
    """Machine-readable readiness report for the GUI wizard and `rae doctor`.

    When ``strict_auth`` is True (GUI first-run), a missing API key is ``error``
    so the wizard cannot finish on a warn. CLI dry-run stays warn-tolerant.
    """
    checks: list[dict[str, str]] = []
    sdk = str(config.get("sdk", "claude") or "claude")
    agent_provider = str(config.get("agent_provider", "chrome-mcp") or "chrome-mcp")
    local_opencode = uses_local_opencode(config)

    env_var = SDK_ENV_VARS.get(sdk)
    if env_var is None:
        checks.append(_check("sdk", "error", f"unknown sdk {sdk!r}"))
    elif local_opencode:
        provider = str(config.get("opencode_provider") or "")
        model = str(config.get("opencode_model") or "")
        checks.append(
            _check(
                f"sdk:{sdk}",
                "ok",
                f"local {provider}/{model or 'model'} — cloud API key not required",
            )
        )
    elif os.environ.get(env_var):
        checks.append(_check(f"sdk:{sdk}", "ok", f"{env_var} present"))
    else:
        status = "error" if strict_auth else "warn"
        msg = (
            f"{env_var} not set — add it in the wizard or your environment"
            if strict_auth
            else f"{env_var} not set in env (the SDK may still resolve auth via a config file)"
        )
        checks.append(_check(f"sdk:{sdk}", status, msg))

    if agent_provider not in ("auto", "chrome-mcp", "agent-browser"):
        checks.append(_check("agent_provider", "error", f"unknown agent_provider {agent_provider!r}"))
    else:
        checks.append(_check("agent_provider", "ok", agent_provider))

    node = shutil.which("node")
    if node is None:
        checks.append(_check("node", "error", "node not found in PATH"))
    else:
        try:
            ver = subprocess.run(
                [node, "--version"], capture_output=True, text=True, errors="replace", timeout=5
            ).stdout.strip()
            checks.append(_check("node", "ok", ver or node))
        except Exception as e:
            checks.append(_check("node", "warn", f"could not query version: {e}"))

    npx = shutil.which("npx")
    if npx is None:
        checks.append(_check("npx", "error", "npx not found in PATH"))
    else:
        checks.append(_check("npx", "ok", npx))

    if agent_provider == "chrome-mcp" and not headless:
        auto = check_auto_connect()
        checks.append(
            _check(
                "chrome-mcp:auto-connect",
                "ok" if auto.ok else "error",
                auto.message,
            )
        )
    elif agent_provider == "chrome-mcp" and headless:
        checks.append(_check("chrome-mcp:auto-connect", "ok", "skipped (--headless)"))

    base = Path(config.get("output_dir") or "~/.reverse-api/runs").expanduser()
    try:
        base.mkdir(parents=True, exist_ok=True)
        checks.append(_check("output_dir", "ok", str(base)))
    except OSError as e:
        checks.append(_check("output_dir", "error", f"{base}: {e}"))

    checks.append(
        _check(
            "onboarding",
            "ok" if is_onboarding_complete(config) else "warn",
            "complete" if is_onboarding_complete(config) else "first-run wizard not finished",
        )
    )

    has_error = any(c["status"] == "error" for c in checks)
    return {
        "schema_version": DOCTOR_SCHEMA_VERSION,
        "ready": not has_error,
        "sdk": sdk,
        "agent_provider": agent_provider,
        "opencode_provider": str(config.get("opencode_provider") or ""),
        "opencode_model": str(config.get("opencode_model") or ""),
        "local_llm": local_opencode,
        "onboarding_complete": is_onboarding_complete(config),
        "checks": checks,
        "chrome_guide": chrome_setup_guide(),
        "error": next((f"{c['name']}: {c['message']}" for c in checks if c["status"] == "error"), None),
    }
