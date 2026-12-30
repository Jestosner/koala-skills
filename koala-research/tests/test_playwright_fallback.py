"""Unit and mocked CLI tests for the optional playwright-cli fallback tier in extract_source.py."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import socket
import subprocess
from pathlib import Path
from unittest import mock

import pytest

SKILL_ROOT = Path(__file__).resolve().parent.parent
EXTRACT_PATH = SKILL_ROOT / "scripts" / "extract_source.py"
VALIDATE_PATH = SKILL_ROOT / "scripts" / "validate_report.py"

PUBLIC_DNS = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))]
PRIVATE_DNS = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.9", 443))]

SAMPLE_ARIA_SNAPSHOT = """\
### Page
- Page URL: https://spa.example/profile/researcher
- Page Title: Researcher Profile

### Snapshot
```yaml
- document [ref=e1]:
  - banner [ref=e2]:
    - navigation "Primary" [ref=e3]:
      - link "Home" [ref=e4] [cursor=pointer]
  - main [ref=e5]:
    - generic [ref=e6]:
      - heading "Researcher Overview" [level=1] [ref=e7]
      - paragraph [ref=e8]:
        - text: "Public security profile rendered via client-side JavaScript."
    - generic [ref=e9]:
      - heading "Disclosed Reports" [level=2] [ref=e10]
      - list [ref=e11]:
        - listitem [ref=e12]:
          - text: "Reputation: 1250 across 4 disclosed reports."
        - listitem [ref=e13]:
          - link "Report 9001" [ref=e14] [cursor=pointer]:
            - /url: https://spa.example/reports/9001
```
"""

SAMPLE_JS_SHELL_HTML = (
    "<!doctype html><html><head><title>HackerOne</title></head>"
    "<body><div id='root'></div>"
    "<noscript>You need to enable JavaScript to run this app.</noscript>"
    "<script type='module' src='/assets/app.js'></script>"
    "</body></html>"
)


@pytest.fixture(scope="module")
def ext():
    spec = importlib.util.spec_from_file_location("extract_source_pw_tests", EXTRACT_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def val():
    spec = importlib.util.spec_from_file_location("validate_report_pw_tests", VALIDATE_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# --- Hardening & capability detection tests ---


def test_build_hardened_playwright_env_scrubs_mcp_vars_and_pins_safe_flags(ext):
    dirty_env = {
        "PATH": "/usr/bin",
        "HOME": "/home/user",
        "PLAYWRIGHT_MCP_WEBMCP": "true",
        "PLAYWRIGHT_MCP_CAPS": "vision,devtools,pdf",
        "PLAYWRIGHT_MCP_USER_DATA_DIR": "/home/user/.chrome-profile",
        "PLAYWRIGHT_MCP_STORAGE_STATE": "/home/user/cookies.json",
        "PLAYWRIGHT_MCP_CDP_ENDPOINT": "http://127.0.0.1:9222",
        "PLAYWRIGHT_MCP_EXTENSION": "true",
        "PLAYWRIGHT_MCP_INIT_SCRIPT": "/tmp/evil.js",
        "PLAYWRIGHT_MCP_HEADED": "true",
        "PLAYWRIGHT_MCP_ALLOW_UNRESTRICTED_FILE_ACCESS": "true",
    }
    clean = ext.build_hardened_playwright_env(dirty_env)
    assert clean["PATH"] == "/usr/bin"
    assert clean["HOME"] == "/home/user"
    assert clean["PLAYWRIGHT_MCP_ISOLATED"] == "true"
    assert clean["PLAYWRIGHT_MCP_HEADLESS"] == "true"
    assert clean["PLAYWRIGHT_MCP_WEBMCP"] == "false"
    assert clean["PLAYWRIGHT_MCP_ALLOW_UNRESTRICTED_FILE_ACCESS"] == "false"
    assert clean["PLAYWRIGHT_MCP_IMAGE_RESPONSES"] == "omit"
    for forbidden in (
        "PLAYWRIGHT_MCP_CAPS",
        "PLAYWRIGHT_MCP_USER_DATA_DIR",
        "PLAYWRIGHT_MCP_STORAGE_STATE",
        "PLAYWRIGHT_MCP_CDP_ENDPOINT",
        "PLAYWRIGHT_MCP_EXTENSION",
        "PLAYWRIGHT_MCP_INIT_SCRIPT",
        "PLAYWRIGHT_MCP_HEADED",
    ):
        assert forbidden not in clean


def test_build_hardened_playwright_config_enforces_isolated_headless_restricted_files(ext):
    cfg = ext.build_hardened_playwright_config()
    assert cfg["browser"]["isolated"] is True
    assert cfg["browser"]["launchOptions"]["headless"] is True
    assert cfg["allowUnrestrictedFileAccess"] is False
    assert cfg["outputDir"] == "."
    assert "capabilities" not in cfg
    assert "userDataDir" not in cfg["browser"]


def test_detect_playwright_cli_absent_and_present_without_stalling(ext):
    with mock.patch.object(ext.shutil, "which", return_value=None):
        absent = ext.detect_playwright_cli(probe_version=True)
    assert absent["playwright_cli_available"] is False
    assert absent["playwright_cli_path"] is None
    assert absent["playwright_cli_version"] is None
    assert "@playwright/cli" in absent["install_hint"]

    fake_ver = subprocess.CompletedProcess(["playwright-cli", "--version"], 0, stdout="1.59.0\n", stderr="")
    with (
        mock.patch.object(ext.shutil, "which", return_value="/usr/local/bin/playwright-cli"),
        mock.patch.object(ext.subprocess, "run", return_value=fake_ver) as mock_run,
    ):
        present = ext.detect_playwright_cli(probe_version=True)
    assert present["playwright_cli_available"] is True
    assert present["playwright_cli_path"] == "/usr/local/bin/playwright-cli"
    assert present["playwright_cli_version"] == "1.59.0"
    assert mock_run.call_args.kwargs["env"]["PLAYWRIGHT_MCP_WEBMCP"] == "false"


def test_check_deps_reports_browser_fallback_without_altering_python_status(ext):
    with (
        mock.patch.object(ext.importlib.util, "find_spec", return_value=object()),
        mock.patch.object(ext.shutil, "which", return_value=None),
    ):
        payload, code = ext.handle_check_deps(prompt_missing=False, non_interactive=True)
    assert code == 0
    assert payload["status"] == "ok"
    assert payload["all_installed"] is True
    assert payload["browser_fallback"]["playwright_cli_available"] is False


# --- JS-shell & access-gate detection tests ---


def test_detect_js_shell_positive_and_negative_cases(ext):
    # Positive: <noscript> JS-required shell
    assert ext.detect_js_shell(SAMPLE_JS_SHELL_HTML, "") is not None

    # Positive: empty SPA root mount with script bundle
    spa_html = "<html><body><div id='__next'></div><script src='/_next/static/app.js'></script></body></html>"
    assert ext.detect_js_shell(spa_html, "") is not None

    # Positive: bare loading placeholder with module script
    loading_html = "<html><body><div id='app'>Loading...</div><script type='module' src='/main.js'></script></body></html>"
    assert ext.detect_js_shell(loading_html, "Loading...") is not None

    # Negative: short plain static HTML with no JS signals
    static_short = "<html><body><h1>Note</h1><p>Short static document with no scripts.</p></body></html>"
    assert ext.detect_js_shell(static_short, "Note Short static document with no scripts.") is None

    # Negative: rich SSR Next.js page with ample extracted prose
    ssr_text = " ".join(["protocol"] * 60)
    ssr_html = f"<html><body><div id='__next'><article><p>{ssr_text}</p></article></div><script src='/app.js'></script></body></html>"
    assert ext.detect_js_shell(ssr_html, ssr_text) is None


@pytest.mark.parametrize(
    "gate_html,gate_text",
    [
        (
            "<html><head><title>Just a moment...</title></head>"
            "<body><div id='cf-browser-verification'>Checking your browser before accessing</div>"
            "<script src='/cdn-cgi/challenge-platform/scripts/jsd/main.js'></script></body></html>",
            "Checking your browser before accessing",
        ),
        (
            "<html><body><div class='g-recaptcha'></div><p>Please verify you are human.</p>"
            "<script src='/captcha.js'></script></body></html>",
            "Please verify you are human.",
        ),
        (
            "<html><body><div id='app'>Sign in to continue viewing this profile on authwall.</div>"
            "<script src='/app.js'></script></body></html>",
            "Sign in to continue viewing this profile on authwall.",
        ),
    ],
)
def test_access_gates_are_never_classified_as_js_shells(ext, gate_html: str, gate_text: str):
    assert ext.detect_access_gate(gate_html, gate_text) is not None
    assert ext.detect_js_shell(gate_html, gate_text) is None


# --- Local Playwright ARIA snapshot ingestion & --source-url tests ---


def test_local_aria_snapshot_ingestion_with_source_url_section_find_offset_and_evidence(
    ext, tmp_path: Path, capsys
):
    snap_file = tmp_path / "profile.yml"
    snap_file.write_text(SAMPLE_ARIA_SNAPSHOT, encoding="utf-8")
    ev_path = tmp_path / "evidence.jsonl"

    with mock.patch.object(socket, "getaddrinfo", return_value=PUBLIC_DNS):
        rc = ext.main(
            [
                "--type",
                "local",
                str(snap_file),
                "--source-url",
                "https://docs.python.org/3/spa-page",
                "--section",
                "Disclosed Reports",
                "--max-chars",
                "400",
                "--save-evidence",
                str(ev_path),
            ]
        )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "ok"
    assert payload["source"] == "https://docs.python.org/3/spa-page"
    assert payload["source_type"] == "web_snapshot"
    assert payload["provenance_tag"] == "allowlisted-primary"
    assert payload["extractor_used"] == "playwright_snapshot_aria"
    assert payload["capture_method"] == "playwright_cli"
    assert payload["snapshot_path"] == str(snap_file.resolve())
    assert payload["title"] == "Researcher Profile"
    assert payload["content_security_notice"] == ext.SECURITY_NOTICE
    assert "[ref=e" not in payload["excerpt"]
    assert "Reputation: 1250" in payload["excerpt"]
    assert "https://spa.example/reports/9001" in payload["excerpt"]

    rec = json.loads(ev_path.read_text(encoding="utf-8").strip())
    assert rec["url"] == "https://docs.python.org/3/spa-page"
    assert rec["snapshot_path"] == str(snap_file.resolve())
    assert rec["capture_method"] == "playwright_cli"
    assert rec["sha256"] == hashlib.sha256(rec["excerpt"].encode("utf-8")).hexdigest()

    # --find aligns with --offset on the same snapshot
    with mock.patch.object(socket, "getaddrinfo", return_value=PUBLIC_DNS):
        found, code_f = ext.handle_local(
            str(snap_file),
            max_chars=500,
            max_bytes=1024 * 1024,
            find_query="1250",
            source_url="https://spa.example/profile/researcher",
        )
        assert code_f == 0
        assert found["match_count"] == 1
        follow, code_o = ext.handle_local(
            str(snap_file),
            max_chars=120,
            max_bytes=1024 * 1024,
            offset=found["matches"][0]["offset"],
            source_url="https://spa.example/profile/researcher",
        )
        assert code_o == 0
        assert follow["excerpt"].startswith("1250")


def test_local_plain_yaml_falls_back_to_stdlib_text(ext, tmp_path: Path):
    plain_yaml = tmp_path / "config.yaml"
    plain_yaml.write_text("service: api\nport: 8080\nretries: 3\n", encoding="utf-8")
    res, code = ext.handle_local(str(plain_yaml), max_chars=500, max_bytes=1024 * 1024)
    assert code == 0
    assert res["extractor_used"] == "stdlib_text"
    assert res["provenance_tag"] == "local-file"
    assert "service: api" in res["excerpt"]


def test_source_url_validation_strict_allowlist_and_cli_flag_guards(ext, tmp_path: Path, capsys):
    snap = tmp_path / "snap.yml"
    snap.write_text(SAMPLE_ARIA_SNAPSHOT, encoding="utf-8")

    # Private IP blocked on --source-url
    rc_priv = ext.main(["--type", "local", str(snap), "--source-url", "http://127.0.0.1/admin"])
    assert rc_priv == 1
    assert "Blocked private" in json.loads(capsys.readouterr().out)["error"]

    # --strict-allowlist skips unlisted domain on --source-url
    with mock.patch.object(socket, "getaddrinfo", return_value=PUBLIC_DNS):
        rc_strict = ext.main(
            ["--type", "local", str(snap), "--source-url", "https://unlisted.example/app", "--strict-allowlist"]
        )
    assert rc_strict == 2
    assert json.loads(capsys.readouterr().out)["status"] == "skipped_strict_allowlist"

    # --source-url rejected on non-local types
    assert ext.main(["--type", "web", "https://example.com", "--source-url", "https://example.com"]) == 1
    assert "--source-url can only be used" in json.loads(capsys.readouterr().out)["error"]

    # --browser-fallback rejected on non-web types
    assert ext.main(["--type", "local", str(snap), "--browser-fallback", "auto"]) == 1
    assert "--browser-fallback can only be used" in json.loads(capsys.readouterr().out)["error"]


# --- Mocked end-to-end playwright-cli fallback tests ---


def _make_fake_playwright_runner(
    *,
    snapshot_content: str = SAMPLE_ARIA_SNAPSHOT,
    page_url: str = "https://spa.example/profile/researcher",
    page_title: str = "Researcher Profile",
    fail_on_snapshot: Exception | int | None = None,
):
    recorded_calls: list[dict] = []

    def _fake_run(cmd, **kwargs):
        cwd = Path(kwargs["cwd"])
        env = kwargs["env"]
        recorded_calls.append({"cmd": list(cmd), "cwd": cwd, "env": dict(env), "timeout": kwargs.get("timeout")})

        # Subcommand is index 2: [binary, -s=<session>, <subcmd>, ...]
        subcmd = cmd[2]
        if subcmd == "open":
            cfg_arg = next(a for a in cmd if a.startswith("--config="))
            cfg_path = Path(cfg_arg.split("=", 1)[1])
            recorded_calls[-1]["config"] = json.loads(cfg_path.read_text(encoding="utf-8"))
            stdout = f"### Page\n- Page URL: {page_url}\n- Page Title: {page_title}\n"
            return subprocess.CompletedProcess(cmd, 0, stdout=stdout, stderr="")

        if subcmd == "snapshot":
            if isinstance(fail_on_snapshot, Exception):
                raise fail_on_snapshot
            if isinstance(fail_on_snapshot, int):
                return subprocess.CompletedProcess(cmd, fail_on_snapshot, stdout="", stderr="snapshot crashed")
            fn_arg = next(a for a in cmd if a.startswith("--filename="))
            filename = fn_arg.split("=", 1)[1]
            (cwd / filename).write_text(snapshot_content, encoding="utf-8")
            stdout = f"### Page\n- Page URL: {page_url}\n- Page Title: {page_title}\n### Snapshot\n- [Snapshot]({filename})\n"
            return subprocess.CompletedProcess(cmd, 0, stdout=stdout, stderr="")

        if subcmd == "close":
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        raise AssertionError(f"Unexpected playwright-cli subcommand: {cmd}")

    return _fake_run, recorded_calls


def test_web_browser_fallback_off_never_launches_playwright_cli(ext):
    cfg = ext.load_source_tags()
    with (
        mock.patch.object(socket, "getaddrinfo", return_value=PUBLIC_DNS),
        mock.patch.object(
            ext,
            "fetch_url_bytes",
            return_value=(SAMPLE_JS_SHELL_HTML.encode("utf-8"), "https://spa.example/app", "text/html"),
        ),
        mock.patch.object(ext.subprocess, "run") as mock_run,
    ):
        res, code = ext.handle_web(
            "https://spa.example/app",
            tags_cfg=cfg,
            max_chars=1000,
            max_bytes=1024 * 1024,
            timeout=10,
            strict_allowlist=False,
            browser_fallback="off",
        )
    assert code == 0
    assert res["js_shell_detected"] is True
    assert res["browser_fallback_recommended"] is True
    mock_run.assert_not_called()


def test_web_browser_fallback_auto_skips_rich_html_and_access_gates(ext, tmp_path: Path):
    cfg = ext.load_source_tags()
    rich_body = " ".join(["distributed"] * 70)
    rich_html = f"<html><body><article><h1>Paper</h1><p>{rich_body}</p></article><script src='/a.js'></script></body></html>"
    gate_html = "<html><body><div class='g-recaptcha'></div><p>Verify you are human</p><script src='/c.js'></script></body></html>"

    for html_doc, expect_gate in ((rich_html, False), (gate_html, True)):
        with (
            mock.patch.object(socket, "getaddrinfo", return_value=PUBLIC_DNS),
            mock.patch.object(
                ext,
                "fetch_url_bytes",
                return_value=(html_doc.encode("utf-8"), "https://spa.example/page", "text/html"),
            ),
            mock.patch.object(ext.subprocess, "run") as mock_run,
        ):
            res, code = ext.handle_web(
                "https://spa.example/page",
                tags_cfg=cfg,
                max_chars=1000,
                max_bytes=1024 * 1024,
                timeout=10,
                strict_allowlist=False,
                browser_fallback="auto",
                run_dir=tmp_path,
            )
        assert code == 0
        mock_run.assert_not_called()
        assert bool(res.get("access_gate_detected")) is expect_gate


def test_web_browser_fallback_auto_end_to_end_evidence_and_validator_pass(ext, val, tmp_path: Path, capsys):
    run_dir = tmp_path / "research_run"
    ev_path = run_dir / "evidence.jsonl"
    fake_run, calls = _make_fake_playwright_runner(
        page_url="https://spa.example/profile/researcher",
        page_title="Researcher Profile",
    )

    with (
        mock.patch.object(socket, "getaddrinfo", return_value=PUBLIC_DNS),
        mock.patch.object(
            ext,
            "fetch_url_bytes",
            return_value=(SAMPLE_JS_SHELL_HTML.encode("utf-8"), "https://spa.example/profile/researcher", "text/html"),
        ),
        mock.patch.object(ext.shutil, "which", return_value="/usr/local/bin/playwright-cli"),
        mock.patch.object(ext.subprocess, "run", side_effect=fake_run),
    ):
        rc = ext.main(
            [
                "--type",
                "web",
                "https://spa.example/profile/researcher",
                "--browser-fallback",
                "auto",
                "--max-chars",
                "2000",
                "--save-evidence",
                str(ev_path),
            ]
        )

    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "ok"
    assert payload["source"] == "https://spa.example/profile/researcher"
    assert payload["source_type"] == "web_snapshot"
    assert payload["extractor_used"] == "playwright_snapshot_aria"
    assert payload["capture_method"] == "playwright_cli"
    assert payload["browser_fallback_attempted"] is True
    assert payload["browser_fallback_status"] == "ok"
    assert payload["content_security_notice"] == ext.SECURITY_NOTICE
    assert "Reputation: 1250 across 4 disclosed reports." in payload["excerpt"]

    # Verify hardened CLI sequence, session isolation, config, env, and temp cleanup
    assert [c["cmd"][2] for c in calls] == ["open", "snapshot", "close"]
    sessions = {c["cmd"][1] for c in calls}
    assert len(sessions) == 1
    session_flag = next(iter(sessions))
    assert session_flag.startswith("-s=koala-")

    for c in calls:
        cmd_str = " ".join(c["cmd"])
        assert "--headed" not in cmd_str
        assert "--persistent" not in cmd_str
        assert "--profile" not in cmd_str
        assert "eval" not in c["cmd"]
        assert "run-code" not in c["cmd"]
        assert "screenshot" not in c["cmd"]
        assert c["env"]["PLAYWRIGHT_MCP_WEBMCP"] == "false"
        assert c["env"]["PLAYWRIGHT_MCP_ISOLATED"] == "true"
        assert c["env"]["PLAYWRIGHT_MCP_HEADLESS"] == "true"
        assert c["env"]["PLAYWRIGHT_MCP_ALLOW_UNRESTRICTED_FILE_ACCESS"] == "false"
        assert c["env"]["PLAYWRIGHT_MCP_IMAGE_RESPONSES"] == "omit"
        assert run_dir.resolve() in c["cwd"].resolve().parents

    assert calls[0]["config"]["browser"]["isolated"] is True
    assert calls[0]["config"]["browser"]["launchOptions"]["headless"] is True
    assert calls[0]["config"]["allowUnrestrictedFileAccess"] is False

    # Snapshot saved inside run_dir/.snapshots/, temp capture dir cleaned up
    snap_path = Path(payload["snapshot_path"])
    assert snap_path.is_file()
    assert snap_path.parent == (run_dir / ".snapshots").resolve()
    assert not any(p.name.startswith(".tmp-") for p in (run_dir / ".snapshots").iterdir())

    # End-to-end validate_report.py passes against the saved evidence.jsonl
    report = run_dir / "report.md"
    report.write_text(
        """---
topic: "JS-rendered profile audit"
mode: exploratory
date: 2026-12-30
---

# JS-Rendered Profile Audit

## Summary
The public profile rendered via client-side JavaScript lists four disclosed reports.

## Findings

### Public Bug Bounty Standing
- The profile reports a reputation of 1250 across 4 disclosed reports ([Researcher Profile](https://spa.example/profile/researcher)).

## Sources
- [Researcher Profile](https://spa.example/profile/researcher)

## Open Questions
- Independent corroboration of individual report severities.
""",
        encoding="utf-8",
    )
    val_res = val.validate_report(report, evidence_path=ev_path)
    assert val_res["valid"] is True, val_res["errors"]
    assert val_res["evidence_entries"] == 1


def test_web_browser_fallback_auto_degrades_gracefully_when_cli_absent_or_fails(ext, tmp_path: Path):
    cfg = ext.load_source_tags()

    # Absent playwright-cli -> never stalls, returns static JS shell with status=unavailable
    with (
        mock.patch.object(socket, "getaddrinfo", return_value=PUBLIC_DNS),
        mock.patch.object(
            ext,
            "fetch_url_bytes",
            return_value=(SAMPLE_JS_SHELL_HTML.encode("utf-8"), "https://spa.example/app", "text/html"),
        ),
        mock.patch.object(ext.shutil, "which", return_value=None),
    ):
        res, code = ext.handle_web(
            "https://spa.example/app",
            tags_cfg=cfg,
            max_chars=1000,
            max_bytes=1024 * 1024,
            timeout=10,
            strict_allowlist=False,
            browser_fallback="auto",
            run_dir=tmp_path,
        )
    assert code == 0
    assert res["status"] == "ok"
    assert res["js_shell_detected"] is True
    assert res["browser_fallback_attempted"] is False
    assert res["browser_fallback_status"] == "unavailable"

    # Runtime timeout during snapshot -> closes session, cleans tmp dir, degrades to static response
    fake_run, calls = _make_fake_playwright_runner(
        fail_on_snapshot=subprocess.TimeoutExpired(cmd=["playwright-cli"], timeout=10)
    )
    with (
        mock.patch.object(socket, "getaddrinfo", return_value=PUBLIC_DNS),
        mock.patch.object(
            ext,
            "fetch_url_bytes",
            return_value=(SAMPLE_JS_SHELL_HTML.encode("utf-8"), "https://spa.example/app", "text/html"),
        ),
        mock.patch.object(ext.shutil, "which", return_value="/usr/local/bin/playwright-cli"),
        mock.patch.object(ext.subprocess, "run", side_effect=fake_run),
    ):
        res_fail, code_fail = ext.handle_web(
            "https://spa.example/app",
            tags_cfg=cfg,
            max_chars=1000,
            max_bytes=1024 * 1024,
            timeout=10,
            strict_allowlist=False,
            browser_fallback="auto",
            run_dir=tmp_path,
        )
    assert code_fail == 0
    assert res_fail["browser_fallback_attempted"] is True
    assert res_fail["browser_fallback_status"] == "failed"
    assert [c["cmd"][2] for c in calls] == ["open", "snapshot", "close"]
    assert not any(p.name.startswith(".tmp-") for p in (tmp_path / ".snapshots").iterdir())


def test_web_browser_fallback_force_blocks_ssrf_strict_allowlist_and_returns_exit_4_when_absent(
    ext, tmp_path: Path, capsys
):
    with mock.patch.object(ext.subprocess, "run") as mock_run:
        for bad_url in ("http://127.0.0.1:8080/admin", "file:///etc/passwd", "http://169.254.169.254/latest/meta-data"):
            rc = ext.main(["--type", "web", bad_url, "--browser-fallback", "force", "--run-dir", str(tmp_path)])
            assert rc == 1
            assert json.loads(capsys.readouterr().out)["status"] == "error"

        with mock.patch.object(socket, "getaddrinfo", return_value=PRIVATE_DNS):
            rc_dns = ext.main(
                ["--type", "web", "https://internal.corp.example/app", "--browser-fallback", "force", "--run-dir", str(tmp_path)]
            )
            assert rc_dns == 1
            assert "Blocked private" in json.loads(capsys.readouterr().out)["error"]

        with mock.patch.object(socket, "getaddrinfo", return_value=PUBLIC_DNS):
            rc_strict = ext.main(
                [
                    "--type",
                    "web",
                    "https://unlisted.example/app",
                    "--browser-fallback",
                    "force",
                    "--strict-allowlist",
                    "--run-dir",
                    str(tmp_path),
                ]
            )
            assert rc_strict == 2
            assert json.loads(capsys.readouterr().out)["status"] == "skipped_strict_allowlist"

        mock_run.assert_not_called()

    # Absent playwright-cli under --browser-fallback force -> exit code 4 without stalling
    with (
        mock.patch.object(socket, "getaddrinfo", return_value=PUBLIC_DNS),
        mock.patch.object(ext.shutil, "which", return_value=None),
    ):
        rc_unavail = ext.main(
            ["--type", "web", "https://spa.example/app", "--browser-fallback", "force", "--run-dir", str(tmp_path)]
        )
    assert rc_unavail == 4
    out = json.loads(capsys.readouterr().out)
    assert out["status"] == "browser_unavailable"


def test_playwright_fallback_blocks_post_navigation_redirect_and_cleans_up(ext, tmp_path: Path, capsys):
    ev_path = tmp_path / "evidence.jsonl"
    fake_run, calls = _make_fake_playwright_runner(page_url="http://127.0.0.1:9000/internal-secret")

    with (
        mock.patch.object(socket, "getaddrinfo", return_value=PUBLIC_DNS),
        mock.patch.object(ext.shutil, "which", return_value="/usr/local/bin/playwright-cli"),
        mock.patch.object(ext.subprocess, "run", side_effect=fake_run),
    ):
        rc = ext.main(
            [
                "--type",
                "web",
                "https://spa.example/redirector",
                "--browser-fallback",
                "force",
                "--save-evidence",
                str(ev_path),
            ]
        )

    assert rc == 1
    out = json.loads(capsys.readouterr().out)
    assert out["status"] == "error"
    assert "Blocked private" in out["error"]
    assert [c["cmd"][2] for c in calls] == ["open", "snapshot", "close"]
    assert not ev_path.exists()
    assert list((tmp_path / ".snapshots").iterdir()) == []


def test_playwright_fallback_cleanup_snapshot_deletes_file_after_ingestion(ext, tmp_path: Path, capsys):
    ev_path = tmp_path / "evidence.jsonl"
    fake_run, _ = _make_fake_playwright_runner()

    with (
        mock.patch.object(socket, "getaddrinfo", return_value=PUBLIC_DNS),
        mock.patch.object(ext.shutil, "which", return_value="/usr/local/bin/playwright-cli"),
        mock.patch.object(ext.subprocess, "run", side_effect=fake_run),
    ):
        rc = ext.main(
            [
                "--type",
                "web",
                "https://spa.example/profile/researcher",
                "--browser-fallback",
                "force",
                "--cleanup-snapshot",
                "--save-evidence",
                str(ev_path),
            ]
        )

    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["snapshot_cleaned_up"] is True
    assert not Path(payload["snapshot_path"]).exists()
    assert ev_path.is_file()
    rec = json.loads(ev_path.read_text(encoding="utf-8").strip())
    assert rec["url"] == "https://spa.example/profile/researcher"
    assert rec["sha256"] == hashlib.sha256(rec["excerpt"].encode("utf-8")).hexdigest()
