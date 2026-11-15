"""Unit tests for GUI/CLI first-run onboarding doctor."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

from reverse_api.config import ConfigManager
from reverse_api.onboarding import (
    CHROME_SETUP_STEPS,
    SDK_ENV_VARS,
    build_doctor_report,
    chrome_setup_guide,
    is_onboarding_complete,
    mark_onboarding_complete,
    reset_onboarding,
)


class TestChromeGuide:
    def test_steps_include_inspect_url(self) -> None:
        guide = chrome_setup_guide()
        assert guide["url"] == "chrome://inspect/#remote-debugging"
        assert len(guide["steps"]) >= 3
        joined = " ".join(s["title"] + " " + s["detail"] for s in guide["steps"])
        assert "Allow remote debugging" in joined or "remote debugging" in joined.lower()

    def test_chrome_setup_steps_constant(self) -> None:
        assert all("id" in s and "title" in s and "detail" in s for s in CHROME_SETUP_STEPS)


class TestDoctorReport:
    def test_report_shape(self, tmp_path: Path, monkeypatch) -> None:
        monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-not-real")
        cfg = ConfigManager(tmp_path / "config.json")
        with patch("reverse_api.onboarding.check_auto_connect") as mock_chrome:
            mock_chrome.return_value.ok = True
            mock_chrome.return_value.message = "Chrome remote debugging reachable on port 9222"
            report = build_doctor_report(cfg, headless=False)
        assert report["schema_version"] == 1
        assert report["ready"] is True or report["ready"] is False
        assert "checks" in report
        assert "chrome_guide" in report
        names = {c["name"] for c in report["checks"]}
        assert "sdk:claude" in names
        assert any(c["name"] == "sdk:claude" and c["status"] == "ok" for c in report["checks"])
        # Never leak the key value
        blob = json.dumps(report)
        assert "sk-test-not-real" not in blob

    def test_missing_key_is_error_for_gui_ready(self, tmp_path: Path, monkeypatch) -> None:
        monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
        cfg = ConfigManager(tmp_path / "config.json")
        with patch("reverse_api.onboarding.check_auto_connect") as mock_chrome:
            mock_chrome.return_value.ok = True
            mock_chrome.return_value.message = "ok"
            report = build_doctor_report(cfg, headless=False, strict_auth=True)
        assert report["ready"] is False
        auth = next(c for c in report["checks"] if c["name"].startswith("sdk:"))
        assert auth["status"] == "error"

    def test_chrome_error_when_headed_chrome_mcp(self, tmp_path: Path, monkeypatch) -> None:
        monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
        cfg = ConfigManager(tmp_path / "config.json")
        cfg.set("agent_provider", "chrome-mcp")
        with patch("reverse_api.onboarding.check_auto_connect") as mock_chrome:
            mock_chrome.return_value.ok = False
            mock_chrome.return_value.message = "Chrome remote debugging is not enabled"
            report = build_doctor_report(cfg, headless=False, strict_auth=True)
        chrome = next(c for c in report["checks"] if c["name"] == "chrome-mcp:auto-connect")
        assert chrome["status"] == "error"
        assert report["ready"] is False


class TestOnboardingFlag:
    def test_mark_complete(self, tmp_path: Path) -> None:
        cfg = ConfigManager(tmp_path / "config.json")
        assert is_onboarding_complete(cfg) is False
        mark_onboarding_complete(cfg)
        assert is_onboarding_complete(cfg) is True
        assert cfg.get("onboarding_complete") is True

    def test_reset_clears_complete(self, tmp_path: Path) -> None:
        cfg = ConfigManager(tmp_path / "config.json")
        mark_onboarding_complete(cfg)
        reset_onboarding(cfg)
        assert is_onboarding_complete(cfg) is False
        assert cfg.get("onboarding_complete") is False


class TestSdkEnvMap:
    def test_known_sdks(self) -> None:
        assert SDK_ENV_VARS["claude"] == "ANTHROPIC_API_KEY"
        assert "cursor" in SDK_ENV_VARS


class TestLocalAuth:
    def test_local_ollama_skips_api_key_in_strict_mode(self, tmp_path: Path, monkeypatch) -> None:
        monkeypatch.delenv("OPENCODE_API_KEY", raising=False)
        monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
        cfg = ConfigManager(tmp_path / "config.json")
        cfg.update(
            {
                "sdk": "opencode",
                "opencode_provider": "ollama",
                "opencode_model": "qwen3:8b",
                "ollama_base_url": "http://127.0.0.1:11434",
            }
        )
        with patch("reverse_api.onboarding.check_auto_connect") as mock_chrome:
            mock_chrome.return_value.ok = True
            mock_chrome.return_value.message = "ok"
            report = build_doctor_report(cfg, headless=True, strict_auth=True)
        auth = next(c for c in report["checks"] if c["name"].startswith("sdk:"))
        assert auth["status"] == "ok"
        assert "local" in auth["message"]
        assert report["ready"] is True

    def test_local_llamacpp_skips_api_key_in_strict_mode(self, tmp_path: Path, monkeypatch) -> None:
        monkeypatch.delenv("OPENCODE_API_KEY", raising=False)
        cfg = ConfigManager(tmp_path / "config.json")
        cfg.update(
            {
                "sdk": "opencode",
                "opencode_provider": "llamacpp",
                "opencode_model": "local-gguf",
            }
        )
        with patch("reverse_api.onboarding.check_auto_connect") as mock_chrome:
            mock_chrome.return_value.ok = True
            mock_chrome.return_value.message = "ok"
            report = build_doctor_report(cfg, headless=True, strict_auth=True)
        assert any(c["name"] == "sdk:opencode" and c["status"] == "ok" for c in report["checks"])
        assert report["ready"] is True
