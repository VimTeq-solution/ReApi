"""Local LLM discovery and OpenCode wiring for Ollama and llama.cpp."""

from __future__ import annotations

import asyncio
import json
import os
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

import httpx2 as httpx

from .config import ConfigManager

DEFAULT_HOST = "127.0.0.1"
LOCAL_PROVIDER_SPECS: tuple[dict[str, Any], ...] = (
    {
        "id": "ollama",
        "label": "Ollama",
        "default_port": 11434,
        "hint": "Default port 11434 · tool-capable models with ≥64k context",
    },
    {
        "id": "llamacpp",
        "label": "llama.cpp",
        "default_port": 8080,
        "hint": "OpenAI-compatible server · default port 8080 · /v1/models",
    },
)
LOCAL_PROVIDER_IDS = frozenset(spec["id"] for spec in LOCAL_PROVIDER_SPECS)
_CONFIG_URL_KEYS = {
    "ollama": "ollama_base_url",
    "llamacpp": "llamacpp_base_url",
}


class LocalLlmError(RuntimeError):
    """Raised when a local LLM endpoint cannot be queried or saved."""


@dataclass(frozen=True)
class LocalModel:
    """A model advertised by a local inference server."""

    id: str
    label: str
    detail: str = ""

    def to_dict(self) -> dict[str, str]:
        return {"id": self.id, "label": self.label, "detail": self.detail}


@dataclass(frozen=True)
class LocalModelCatalog:
    """Result of probing a local provider for installed / loaded models."""

    provider: str
    base_url: str
    models: tuple[LocalModel, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "provider": self.provider,
            "base_url": self.base_url,
            "models": [m.to_dict() for m in self.models],
        }


@dataclass(frozen=True)
class LocalProviderSetup:
    """Validated local provider + selected model for OpenCode env injection."""

    provider: str
    base_url: str
    model_id: str
    models: tuple[LocalModel, ...]


def local_providers() -> list[dict[str, Any]]:
    """Return static provider metadata for the desktop wizard."""

    return [dict(spec) for spec in LOCAL_PROVIDER_SPECS]


def build_base_url(host: str, port: int) -> str:
    """Normalize host+port into a loopback-friendly http base URL."""

    cleaned_host = (host or DEFAULT_HOST).strip() or DEFAULT_HOST
    if "://" in cleaned_host:
        parsed = urlparse(cleaned_host)
        cleaned_host = parsed.hostname or DEFAULT_HOST
    try:
        port_i = int(port)
    except (TypeError, ValueError) as e:
        raise LocalLlmError(f"Invalid port {port!r}") from e
    if not (1 <= port_i <= 65535):
        raise LocalLlmError(f"Port must be between 1 and 65535, got {port_i}")
    return f"http://{cleaned_host}:{port_i}"


def default_port(provider: str) -> int:
    for spec in LOCAL_PROVIDER_SPECS:
        if spec["id"] == provider:
            return int(spec["default_port"])
    raise LocalLlmError(f"unknown local provider {provider!r}")


def _normalize_provider(provider: str) -> str:
    pid = (provider or "").strip().lower()
    if pid in {"llama.cpp", "llama-cpp", "llama_cpp"}:
        pid = "llamacpp"
    if pid not in LOCAL_PROVIDER_IDS:
        raise LocalLlmError(f"unknown local provider {provider!r}; expected one of {sorted(LOCAL_PROVIDER_IDS)}")
    return pid


async def list_local_models(
    provider: str,
    *,
    host: str = DEFAULT_HOST,
    port: int | None = None,
    timeout: float = 5.0,
) -> LocalModelCatalog:
    """Query a running local server and return its model ids for the wizard dropdown."""

    pid = _normalize_provider(provider)
    port_i = int(port) if port is not None else default_port(pid)
    base_url = build_base_url(host, port_i)
    async with httpx.AsyncClient(base_url=base_url, timeout=timeout) as client:
        try:
            if pid == "ollama":
                models = await _list_ollama(client, base_url)
            else:
                models = await _list_openai_compatible(client, base_url)
        except httpx.HTTPStatusError as e:
            raise LocalLlmError(f"{pid} at {base_url} returned HTTP {e.response.status_code}") from e
        except httpx.RequestError as e:
            raise LocalLlmError(f"{pid} is not responding at {base_url}: {e}") from e
    return LocalModelCatalog(provider=pid, base_url=base_url, models=models)


def _ollama_context_length(show: dict[str, Any]) -> int:
    model_info = show.get("model_info") or {}
    if not isinstance(model_info, dict):
        return 0
    architecture = str(model_info.get("general.architecture") or "").strip()
    keys = [f"{architecture}.context_length"] if architecture else []
    keys.extend(key for key in model_info if str(key).endswith(".context_length") and key not in keys)
    for key in keys:
        try:
            return int(model_info[key])
        except (KeyError, TypeError, ValueError):
            continue
    return 0


async def _list_ollama(client: httpx.AsyncClient, base_url: str) -> tuple[LocalModel, ...]:
    """List Ollama models that meet the same tools + 64k-context bar as the OpenCode runtime."""

    from .ollama_runtime import MIN_OPENCODE_CONTEXT

    response = await client.get("/api/tags")
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload, dict):
        raise LocalLlmError(f"Ollama at {base_url} returned invalid /api/tags JSON.")
    tags = [
        raw
        for raw in payload.get("models") or []
        if isinstance(raw, dict) and str(raw.get("name") or raw.get("model") or "").strip()
    ]

    async def load(tag: dict[str, Any]) -> LocalModel | None:
        name = str(tag.get("name") or tag.get("model")).strip()
        show_response = await client.post("/api/show", json={"model": name})
        show_response.raise_for_status()
        show = show_response.json()
        if not isinstance(show, dict):
            return None
        capabilities = {str(value) for value in show.get("capabilities") or ()}
        context_length = _ollama_context_length(show)
        if "tools" not in capabilities or context_length < MIN_OPENCODE_CONTEXT:
            return None
        details = show.get("details") if isinstance(show.get("details"), dict) else {}
        parameter_size = str((details or {}).get("parameter_size") or "")
        detail_parts = [p for p in (parameter_size, f"{context_length // 1024}k context") if p]
        return LocalModel(id=name, label=name, detail=" · ".join(detail_parts))

    loaded = await asyncio.gather(*(load(tag) for tag in tags))
    return tuple(model for model in loaded if model is not None)


async def _list_openai_compatible(client: httpx.AsyncClient, base_url: str) -> tuple[LocalModel, ...]:
    response = await client.get("/v1/models")
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload, dict):
        raise LocalLlmError(f"Server at {base_url} returned invalid /v1/models JSON.")
    models: list[LocalModel] = []
    for raw in payload.get("data") or []:
        if not isinstance(raw, dict):
            continue
        model_id = str(raw.get("id") or "").strip()
        if not model_id:
            continue
        models.append(LocalModel(id=model_id, label=model_id, detail=""))
    return tuple(models)


def save_local_llm(
    config: ConfigManager,
    *,
    provider: str,
    model: str,
    host: str = DEFAULT_HOST,
    port: int | None = None,
) -> dict[str, Any]:
    """Persist OpenCode + local endpoint settings so the wizard can continue without a cloud key."""

    pid = _normalize_provider(provider)
    model_id = (model or "").strip()
    if not model_id:
        raise LocalLlmError("model is required")
    port_i = int(port) if port is not None else default_port(pid)
    base_url = build_base_url(host, port_i)
    url_key = _CONFIG_URL_KEYS[pid]
    updates = {
        "sdk": "opencode",
        "opencode_provider": pid,
        "opencode_model": model_id,
        url_key: base_url,
    }
    config.update(updates)
    return {
        "sdk": "opencode",
        "opencode_provider": pid,
        "opencode_model": model_id,
        url_key: base_url,
        "base_url": base_url,
    }


def local_base_url(provider: str, config: ConfigManager | None = None) -> str:
    """Resolve the configured base URL for a local provider."""

    pid = _normalize_provider(provider)
    if config is not None:
        configured = str(config.get(_CONFIG_URL_KEYS[pid]) or "").strip()
        if configured:
            return configured.rstrip("/")
    env_key = "RAE_OLLAMA_BASE_URL" if pid == "ollama" else "RAE_LLAMACPP_BASE_URL"
    env = os.environ.get(env_key, "").strip()
    if env:
        if "://" not in env:
            env = f"http://{env}"
        return env.rstrip("/")
    return build_base_url(DEFAULT_HOST, default_port(pid))


async def prepare_local_model(provider: str, model_name: str, *, config: ConfigManager | None = None) -> LocalProviderSetup:
    """Confirm the selected model is still advertised by the local server."""

    pid = _normalize_provider(provider)
    base_url = local_base_url(pid, config)
    parsed = urlparse(base_url)
    host = parsed.hostname or DEFAULT_HOST
    port = parsed.port or default_port(pid)
    catalog = await list_local_models(pid, host=host, port=port)
    selected = next((m for m in catalog.models if m.id == model_name), None)
    if selected is None:
        available = ", ".join(m.id for m in catalog.models) or "none"
        raise LocalLlmError(
            f"{pid} model {model_name!r} was not found at {base_url}. Available: {available}."
        )
    return LocalProviderSetup(
        provider=pid,
        base_url=catalog.base_url,
        model_id=model_name,
        models=catalog.models,
    )


def opencode_local_env(setup: LocalProviderSetup) -> dict[str, str]:
    """Build OPENCODE_CONFIG_CONTENT for an OpenAI-compatible local provider."""

    raw = os.environ.get("OPENCODE_CONFIG_CONTENT", "").strip()
    try:
        config = json.loads(raw) if raw else {}
    except json.JSONDecodeError as e:
        raise LocalLlmError(f"OPENCODE_CONFIG_CONTENT is not valid JSON: {e}") from e
    if not isinstance(config, dict):
        raise LocalLlmError("OPENCODE_CONFIG_CONTENT must contain a JSON object.")

    providers = config.setdefault("provider", {})
    if not isinstance(providers, dict):
        raise LocalLlmError("OPENCODE_CONFIG_CONTENT field 'provider' must be a JSON object.")
    block = providers.setdefault(setup.provider, {})
    if not isinstance(block, dict):
        raise LocalLlmError(f"OPENCODE_CONFIG_CONTENT field 'provider.{setup.provider}' must be a JSON object.")
    block["npm"] = "@ai-sdk/openai-compatible"
    block["name"] = next(
        (spec["label"] for spec in LOCAL_PROVIDER_SPECS if spec["id"] == setup.provider),
        setup.provider,
    )
    options = block.setdefault("options", {})
    if not isinstance(options, dict):
        raise LocalLlmError(f"OPENCODE_CONFIG_CONTENT field 'provider.{setup.provider}.options' must be a JSON object.")
    options["baseURL"] = f"{setup.base_url.rstrip('/')}/v1"
    models = block.setdefault("models", {})
    if not isinstance(models, dict):
        raise LocalLlmError(f"OPENCODE_CONFIG_CONTENT field 'provider.{setup.provider}.models' must be a JSON object.")
    for model in setup.models:
        models[model.id] = {"name": model.label or model.id}
    config["small_model"] = f"{setup.provider}/{setup.model_id}"
    return {"OPENCODE_CONFIG_CONTENT": json.dumps(config, separators=(",", ":"), sort_keys=True)}


async def validate_opencode_local_provider(client: httpx.AsyncClient, provider: str, model_name: str) -> None:
    """Ensure a reused OpenCode server already exposes the selected local model."""

    pid = _normalize_provider(provider)
    response = await client.get("/config", timeout=5.0)
    response.raise_for_status()
    config = response.json()
    if not isinstance(config, dict):
        raise LocalLlmError("OpenCode returned an invalid configuration response.")
    model_config = ((config.get("provider") or {}).get(pid) or {}).get("models") or {}
    if model_name not in model_config:
        raise LocalLlmError(
            "The existing OpenCode server is not configured for "
            f"{pid}/{model_name}. Stop it so RAE can start a configured server."
        )


def uses_local_opencode(config: ConfigManager) -> bool:
    """True when the configured SDK is OpenCode backed by a local inference server."""

    sdk = str(config.get("sdk", "claude") or "claude").lower()
    provider = str(config.get("opencode_provider", "") or "").lower()
    return sdk == "opencode" and provider in LOCAL_PROVIDER_IDS


def prefer_cloud_sdk(config: ConfigManager, *, sdk: str = "claude") -> dict[str, Any]:
    """Switch the wizard back to a cloud SDK (default Claude) after a local setup."""

    chosen = (sdk or "claude").strip().lower() or "claude"
    if chosen not in {"claude", "opencode", "copilot", "cursor"}:
        raise LocalLlmError(f"unknown sdk {sdk!r}")
    config.set("sdk", chosen)
    return {"sdk": chosen, "local_llm": False}

