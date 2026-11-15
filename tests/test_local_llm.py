"""Tests for local LLM discovery (Ollama / llama.cpp) used by the desktop wizard."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from reverse_api.config import ConfigManager
from reverse_api import local_llm


def _response(payload: dict) -> MagicMock:
    response = MagicMock()
    response.raise_for_status = MagicMock()
    response.json.return_value = payload
    return response


def _ollama_show(model: str) -> dict:
    meta = {
        "qwen3:8b": ("qwen3", ["completion", "tools"], "8.0B", 262_144),
        "llama3.2:3b": ("llama", ["completion"], "3.0B", 131_072),
    }
    architecture, capabilities, parameter_size, context_length = meta[model]
    return {
        "capabilities": capabilities,
        "details": {"parameter_size": parameter_size},
        "model_info": {
            "general.architecture": architecture,
            f"{architecture}.context_length": context_length,
        },
    }


@pytest.mark.asyncio
async def test_list_ollama_models_from_port():
    tags = {"models": [{"name": "qwen3:8b", "size": 1}, {"name": "llama3.2:3b", "size": 2}]}
    client = AsyncMock()
    client.get = AsyncMock(return_value=_response(tags))
    client.post = AsyncMock(side_effect=lambda _path, json: _response(_ollama_show(json["model"])))

    with patch.object(local_llm.httpx, "AsyncClient") as async_client:
        async_client.return_value.__aenter__ = AsyncMock(return_value=client)
        async_client.return_value.__aexit__ = AsyncMock(return_value=False)
        catalog = await local_llm.list_local_models("ollama", host="127.0.0.1", port=11434)

    assert catalog.provider == "ollama"
    assert catalog.base_url == "http://127.0.0.1:11434"
    # Only tool-capable models with ≥64k context (llama3.2:3b has no tools)
    assert [m.id for m in catalog.models] == ["qwen3:8b"]
    client.get.assert_awaited_with("/api/tags")


@pytest.mark.asyncio
async def test_list_llamacpp_models_from_port():
    payload = {
        "object": "list",
        "data": [
            {"id": "Qwen2.5-7B-Instruct", "object": "model"},
            {"id": "local-gguf", "object": "model"},
        ],
    }
    client = AsyncMock()
    client.get = AsyncMock(return_value=_response(payload))

    with patch.object(local_llm.httpx, "AsyncClient") as async_client:
        async_client.return_value.__aenter__ = AsyncMock(return_value=client)
        async_client.return_value.__aexit__ = AsyncMock(return_value=False)
        catalog = await local_llm.list_local_models("llamacpp", host="127.0.0.1", port=8080)

    assert catalog.provider == "llamacpp"
    assert catalog.base_url == "http://127.0.0.1:8080"
    assert [m.id for m in catalog.models] == ["Qwen2.5-7B-Instruct", "local-gguf"]
    client.get.assert_awaited_with("/v1/models")


@pytest.mark.asyncio
async def test_list_rejects_unknown_provider():
    with pytest.raises(local_llm.LocalLlmError, match="unknown"):
        await local_llm.list_local_models("not-a-provider", port=1)


def test_save_local_llm_ollama(tmp_path: Path):
    cfg = ConfigManager(tmp_path / "config.json")
    result = local_llm.save_local_llm(
        cfg,
        provider="ollama",
        model="qwen3:8b",
        host="127.0.0.1",
        port=11435,
    )
    assert result["sdk"] == "opencode"
    assert result["opencode_provider"] == "ollama"
    assert result["opencode_model"] == "qwen3:8b"
    assert result["ollama_base_url"] == "http://127.0.0.1:11435"
    assert cfg.get("sdk") == "opencode"
    assert cfg.get("opencode_provider") == "ollama"
    assert cfg.get("opencode_model") == "qwen3:8b"
    assert cfg.get("ollama_base_url") == "http://127.0.0.1:11435"


def test_save_local_llm_llamacpp(tmp_path: Path):
    cfg = ConfigManager(tmp_path / "config.json")
    result = local_llm.save_local_llm(
        cfg,
        provider="llamacpp",
        model="local-gguf",
        host="127.0.0.1",
        port=8080,
    )
    assert result["opencode_provider"] == "llamacpp"
    assert result["llamacpp_base_url"] == "http://127.0.0.1:8080"
    assert cfg.get("llamacpp_base_url") == "http://127.0.0.1:8080"
    assert cfg.get("sdk") == "opencode"


def test_provider_catalog_exposes_defaults():
    providers = local_llm.local_providers()
    ids = {p["id"] for p in providers}
    assert ids == {"ollama", "llamacpp"}
    ollama = next(p for p in providers if p["id"] == "ollama")
    assert ollama["default_port"] == 11434
    llamacpp = next(p for p in providers if p["id"] == "llamacpp")
    assert llamacpp["default_port"] == 8080


def test_prefer_cloud_sdk(tmp_path: Path):
    cfg = ConfigManager(tmp_path / "config.json")
    cfg.update({"sdk": "opencode", "opencode_provider": "ollama"})
    result = local_llm.prefer_cloud_sdk(cfg, sdk="claude")
    assert result["sdk"] == "claude"
    assert cfg.get("sdk") == "claude"


def test_opencode_llamacpp_env_builds_openai_compatible_provider():
    setup = local_llm.LocalProviderSetup(
        provider="llamacpp",
        base_url="http://127.0.0.1:8080",
        model_id="local-gguf",
        models=(local_llm.LocalModel(id="local-gguf", label="local-gguf"),),
    )
    env = local_llm.opencode_local_env(setup)
    import json

    config = json.loads(env["OPENCODE_CONFIG_CONTENT"])
    provider = config["provider"]["llamacpp"]
    assert provider["npm"] == "@ai-sdk/openai-compatible"
    assert provider["options"]["baseURL"] == "http://127.0.0.1:8080/v1"
    assert "local-gguf" in provider["models"]
    assert config["small_model"] == "llamacpp/local-gguf"
