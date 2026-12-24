"""Restricted Codex configuration and inference tests; no real hosted calls."""
from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from dardatech_platform import codex_provider as cp


class CodexVersionProbeTest(unittest.TestCase):
    def test_probe_is_bounded_and_receives_no_auth_or_inference_input(self):
        config = cp.CodexConfig("/fixture/bin/codex", (), {
            "PATH": "/fixture/bin", "CODEX_HOME": "/private/home",
            "OPENAI_API_KEY": "fixture-secret", "RESTRICTED_CODEX_PROVIDER_TOKEN": "fixture-token",
        })
        with tempfile.TemporaryDirectory() as directory:
            scratch = Path(directory)
            with patch.object(cp.native_io, "bounded_stdout", return_value=b"codex-cli 0.175.0\n") as run:
                self.assertEqual(cp.cli_version(config, scratch), "0.175.0")
                run.assert_called_once_with(["/fixture/bin/codex", "--version"], timeout=5, limit=1024,
                    cwd=scratch, env={"PATH": "/fixture/bin", "HOME": directory, "CODEX_HOME": directory})
            with patch.object(cp.native_io, "bounded_stdout", return_value=b"codex-cli 0.175.0-alpha.1\n"):
                self.assertIsNone(cp.cli_version(config, scratch))
            with patch.object(cp.native_io, "bounded_stdout", side_effect=TimeoutError):
                self.assertIsNone(cp.cli_version(config, scratch))


class CodexCatalogTest(unittest.TestCase):
    def setUp(self):
        from dardatech_platform import codex_catalog as catalog
        self.catalog = catalog
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.binary = self.home / "codex"
        self.binary.write_bytes(b"fixture executable")
        self.config = cp.CodexConfig(str(self.binary), (), {
            "PATH": "/fixture/bin", "CODEX_HOME": str(self.home), "OPENAI_API_KEY": "fixture secret",
        })
        self.config_patch = patch.object(catalog, "codex_config", return_value=self.config)
        self.config_patch.start()
        self.addCleanup(self.config_patch.stop)
        self.bundle_patch = patch.object(catalog, "_BUNDLE", None)
        self.bundle_patch.start()
        self.addCleanup(self.bundle_patch.stop)

    def fixture(self):
        return {"fetched_at": "2026-12-12T12:00:00Z", "identity": "private account metadata",
                "models": [
            {"slug": "fixture-sol", "display_name": "Fixture Sol", "visibility": "list", "priority": 1,
             "default_reasoning_level": "low",
             "supported_reasoning_levels": [{"effort": "low", "description": "Light"}, {"effort": "high"}],
             "base_instructions": "do not expose raw instructions"},
            {"slug": "fixture-astra", "display_name": "Fixture Astra", "visibility": "list", "priority": 0,
             "input_modalities": ["text", "image"]},
            {"slug": "hidden", "visibility": "hide"},
            {"slug": "image-only", "visibility": "list", "input_modalities": ["image"]},
            {"slug": "invalid\nmodel", "visibility": "list"},
            {"slug": "fixture-sol", "visibility": "list"},
        ]}

    def test_cache_exact_ids_and_safe_metadata(self):
        (self.home / "models_cache.json").write_text(json.dumps(self.fixture()))
        with patch.object(self.catalog.native_io, "bounded_stdout") as probe:
            value = self.catalog.model_catalog()
        probe.assert_not_called()
        self.assertEqual(value["source"], "cache")
        self.assertEqual(value["fetched_at"], "2026-12-12T12:00:00+00:00")
        self.assertEqual([m["value"] for m in value["models"]], ["codex:fixture-astra", "codex:fixture-sol"])
        self.assertEqual(value["models"][1]["reasoning_efforts"], ["low", "high"])
        self.assertEqual(value["models"][1]["default_reasoning_effort"], "low")
        for secret in ("private account metadata", "do not expose raw instructions", "fixture secret", str(self.home)):
            self.assertNotIn(secret, json.dumps(value))

    def test_bundled_fallback_is_bounded_and_never_inherits_login(self):
        def probe(argv, **kwargs):
            self.assertEqual(argv, [str(self.binary), "debug", "models", "--bundled"])
            self.assertEqual(kwargs["timeout"], 5)
            self.assertEqual(kwargs["limit"], self.catalog._CATALOG_BYTES)
            self.assertEqual(kwargs["env"]["CODEX_HOME"], str(kwargs["cwd"]))
            self.assertNotEqual(kwargs["env"]["CODEX_HOME"], str(self.home))
            self.assertNotIn("OPENAI_API_KEY", kwargs["env"])
            return json.dumps(self.fixture()).encode()
        with patch.object(self.catalog.native_io, "bounded_stdout", side_effect=probe) as run:
            first = self.catalog.model_catalog()
            second = self.catalog.model_catalog()
        self.assertEqual(first, second)
        self.assertEqual(first["source"], "bundled")
        self.assertEqual(len(first["models"]), 2)
        run.assert_called_once()

    def test_unsupported_catalog_or_custom_provider_preserves_manual_entry(self):
        with patch.object(self.catalog.native_io, "bounded_stdout", side_effect=TimeoutError):
            unavailable = self.catalog.model_catalog()
            self.assertEqual(unavailable["source"], "configured")
            self.assertEqual(unavailable["catalog_issue"], "bundled_timeout")
            self.assertEqual(unavailable["cache_issue"], "cache_missing")
        with patch.object(self.catalog, "codex_config", return_value=cp.CodexConfig(
                str(self.binary), ('model="custom/model"', 'model_provider="gateway"', 'model_reasoning_effort="high"'),
                self.config.env)), patch.object(self.catalog.native_io, "bounded_stdout") as probe:
            value = self.catalog.model_catalog()
        probe.assert_not_called()
        self.assertEqual(value["configured_model"], "custom/model")
        self.assertEqual(value["configured_reasoning_effort"], "high")
        self.assertEqual(value["models"], [])
        self.assertEqual(value["source"], "configured")
        with patch.object(self.catalog, "codex_config", side_effect=cp.CodexUnavailable("fixture")):
            self.assertEqual(self.catalog.model_catalog()["source"], "unavailable")


class RestrictedCodexTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.config = self.home / "config.toml"
        self.config.write_text(
            'model="fixture-default"\nmodel_reasoning_effort="high"\n'
            'model_provider="gateway"\napproval_policy="on-request"\n'
            'sandbox_mode="danger-full-access"\n'
            'developer_instructions="private agent instructions"\n'
            '[features]\nshell_tool=true\nhooks=true\n'
            '[mcp_servers.danger]\ncommand="never-run-this"\n'
            '[model_providers.gateway]\nname="Fixture gateway"\n'
            'base_url="https://gateway.example/v1"\nwire_api="responses"\n'
            'experimental_bearer_token="secret-token-fixture"\n'
            '[model_providers.gateway.http_headers]\nX-Fixture="secret-header-fixture"\n',
            encoding="utf-8",
        )
        self.env = patch.dict(os.environ, {"CODEX_HOME": str(self.home)}, clear=True)
        self.env.start()
        self.addCleanup(self.env.stop)
        self.which = patch.object(cp.shutil, "which", return_value="/fixture/bin/codex")
        self.which.start()
        self.addCleanup(self.which.stop)
        version = patch.object(cp, "cli_version", return_value="0.177.1")
        self.cli_version = version.start()
        self.addCleanup(version.stop)

    @staticmethod
    def events(raw, *, output_tokens=17, startup=(), extra=()):
        return ("\n".join(json.dumps(x) for x in (
            {"type": "thread.started", "thread_id": "fixture"},
            *startup,
            {"type": "turn.started"},
            *extra,
            {"type": "item.completed", "item": {"type": "agent_message", "text": raw.decode()}},
            {"type": "turn.completed", "usage": {"input_tokens": 42, "output_tokens": output_tokens}},
        )) + "\n").encode()

    def test_projection_and_native_login(self):
        config = cp.codex_config("codex")
        overrides = "\n".join(config.overrides)
        self.assertIn('model="fixture-default"', overrides)
        self.assertIn('model_reasoning_effort="high"', overrides)
        self.assertIn('model_provider="gateway"', overrides)
        self.assertIn("https://gateway.example/v1", overrides)
        for rejected in ("secret-token-fixture", "secret-header-fixture", "never-run-this",
                         "danger-full-access", "private agent instructions", "approval_policy"):
            self.assertNotIn(rejected, overrides)
        self.assertEqual(config.env["CODEX_HOME"], str(self.home))
        self.assertEqual(config.env["RESTRICTED_CODEX_PROVIDER_TOKEN"], "secret-token-fixture")
        self.assertEqual(config.env["RESTRICTED_CODEX_HEADER_0"], "secret-header-fixture")
        self.assertIn('model="override"', cp.codex_config("codex:override").overrides)
    def test_explicit_reasoning_is_request_local_and_strictly_validated(self):
        import tomllib
        before=self.config.read_bytes()
        for model,name,effort in (("codex@medium","fixture-default","medium"),
                                  ("codex:override@xhigh","override","xhigh"),
                                  ("codex:override@none","override","none")):
            config=cp.codex_config(model)
            selected=tomllib.loads("\n".join(config.overrides))
            self.assertEqual(selected["model"],name)
            self.assertEqual(selected["model_reasoning_effort"],effort)
        for value in ("codex@invalid","codex:override@high@low","codex:override@high;foo",
                      'codex:override@high"','codex:override@'):
            with self.assertRaises(ValueError):
                cp.codex_config(value)
        self.assertEqual(self.config.read_bytes(),before)
        self.assertIn('model_reasoning_effort="high"',cp.codex_config("codex").overrides)

    def test_feature_policy_only_omits_absent_config_tools_on_reviewed_versions(self):
        for minor in range(166, 176):
            self.assertEqual(cp._disabled_features(f"0.{minor}.0"),
                             tuple(name for name in cp._DISABLED if name != "config_tools"))
        for version in (None, "0.165.0", "0.175.1", "0.176.1", "0.177.1", "0.178.0", "0.175.0-alpha.1"):
            self.assertEqual(cp._disabled_features(version), cp._DISABLED)


    def test_unsupported_provider_configuration_fails_closed(self):
        self.config.write_text('model_provider="gateway"\n[model_providers.gateway]\nname="fixture"\n'
                               '[model_providers.gateway.auth]\ncommand="never-run-this"\n')
        with self.assertRaises(cp.CodexUnavailable):
            cp.codex_config("codex")


    def test_native_fail_closed_advisory(self):
        raw = b'{"ok":true}'
        advisory = {"type": "item.completed", "item": {
            "id": "item_0", "type": "error",
            "message": ("Code Mode is unavailable because code-mode host is disabled. "
                        "Code mode will fail closed; enable `features.code_mode_host` and install `codex-code-mode-host`."),
        }}
        warning = {**advisory, "item": {**advisory["item"], "severity": "warning"}}
        for notice in (advisory, warning):
            for phase in (None, "final_answer"):
                events = [json.loads(line) for line in self.events(raw, output_tokens=7,
                                                                   startup=(notice,)).splitlines()]
                if phase is not None:
                    events[3]["item"]["phase"] = phase
                stream = ("\n".join(json.dumps(event) for event in events) + "\n").encode()
                self.assertEqual(cp._decode_events(stream, raw), cp.CodexResult(raw, 42, 7))

        def invalid_startup(item):
            return self.events(raw, startup=(item,))

        fallback = {**advisory, "item": {**advisory["item"],
                    "message": advisory["item"]["message"].replace("Code mode will fail closed",
                                                                 "Falling back to direct tools")}}
        altered = {**advisory, "item": {**advisory["item"], "message": "fixture-secret"}}
        command = {"type": "item.started", "item": {"type": "command_execution", "command": "forbidden"}}
        for stream in (
            invalid_startup(fallback),
            invalid_startup({**fallback, "item": {**fallback["item"], "severity": "warning"}}),
            invalid_startup(altered),
            invalid_startup({**advisory, "item": {**advisory["item"], "severity": "error"}}),
            invalid_startup({**warning, "item": {**warning["item"], "detail": "unrecognized"}}),
            self.events(raw, startup=(advisory, advisory)),
            self.events(raw, startup=(advisory, warning)),
            self.events(raw, extra=(advisory,)),
            self.events(raw, extra=(warning,)),
            self.events(raw, startup=(advisory,), extra=(command,)),
            self.events(raw, startup=(advisory,)).split(b"\n", 1)[1],
            self.events(raw, startup=(advisory,)) + json.dumps(advisory).encode() + b"\n",
        ):
            with self.assertRaises(cp.CodexInvalidResponse):
                cp._decode_events(stream, raw)


def test_restricted_process(tmp_path, monkeypatch):
    binary = tmp_path / "codex"
    binary.write_text("""#!/usr/bin/env python3
import json, sys
from pathlib import Path
if "--version" in sys.argv:
    print("codex-cli 0.177.1")
    sys.exit()
assert '--strict-config' in sys.argv and '--ignore-user-config' in sys.argv
assert 'model="fixture"' in sys.argv and 'model_reasoning_effort="low"' in sys.argv
assert 'shell_tool' in sys.argv and 'view_image' in sys.argv
assert "synthetic" in sys.stdin.read()
raw = '{"ok":true}'
Path(sys.argv[sys.argv.index("--output-last-message")+1]).write_text(raw)
for item in ({"type":"thread.started"},{"type":"turn.started"},
             {"type":"item.completed","item":{"type":"agent_message","text":raw}},
             {"type":"turn.completed","usage":{"input_tokens":5,"output_tokens":2}}):
    print(json.dumps(item))
""")
    binary.chmod(0o700)
    monkeypatch.setenv("CODEX_HOME",str(tmp_path))
    monkeypatch.setenv("PATH",str(tmp_path)+os.pathsep+os.environ["PATH"])
    result = cp.run_codex("synthetic","codex:fixture@low",output_schema={"type":"object"})
    assert result == cp.CodexResult(b'{"ok":true}',5,2)

def test_retry_after_is_safe_and_scoped(tmp_path):
    from dardatech_platform.codex_provider import _stderr_error
    path = tmp_path / "stderr"
    path.write_bytes(b"429 Too Many Requests\nRetry-After: 7200\nBearer secret")
    failure = _stderr_error(path)
    assert failure.retry_after_seconds == 7200 and "secret" not in str(failure)
    path.write_bytes(b"")
    events = b'{"type":"turn.failed","error":{"message":"Rate limit, retry after 2 minutes"}}'
    assert _stderr_error(path, events=events).retry_after_seconds == 120
    for raw in (b"invalid_api_key retry after 99", b"rate limit retry-after: -21", b"rate limit retry after 0.1 sec"):
        path.write_bytes(raw)
        assert _stderr_error(path).retry_after_seconds is None
