#!/usr/bin/env python3
"""Stdlib unit and integration tests for ``actions/diff-caps/diff_caps_action.py``."""
from __future__ import annotations

import io
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
import urllib.error
import urllib.request

ACTION_DIR = Path(__file__).resolve().parent
if str(ACTION_DIR) not in sys.path:
    sys.path.insert(0, str(ACTION_DIR))

import diff_caps_action as action  # noqa: E402


FAKE_GARNET_SCRIPT = """#!/usr/bin/env python3
import json
import re
import sys
from pathlib import Path

CAPS_RE = re.compile(r"@caps\\(([^)]*)\\)\\s*def\\s+([A-Za-z_][A-Za-z0-9_]*)")

def parse_surface(path: Path):
    text = path.read_text(encoding="utf-8")
    if "SYNTAX_ERROR" in text:
        print(f"garnet diff-caps: parse error in {path}", file=sys.stderr)
        sys.exit(2)
    agg = set()
    funcs = {}
    wildcard = False
    for match in CAPS_RE.finditer(text):
        caps_raw, fn_name = match.group(1), match.group(2)
        caps = [c.strip() for c in caps_raw.split(",") if c.strip()]
        if "*" in caps:
            wildcard = True
        agg.update(caps)
        funcs[fn_name] = sorted(set(caps))
    return sorted(agg), funcs, wildcard

args = sys.argv[1:]
if args == ["--version"]:
    print("garnet 0.8.4")
    sys.exit(0)
if len(args) != 4 or args[0] != "diff-caps" or args[1] != "--machine":
    print("usage: garnet diff-caps [--machine] <old-path> <new-path>", file=sys.stderr)
    sys.exit(2)

old_agg, old_fns, old_wild = parse_surface(Path(args[2]))
new_agg, new_fns, new_wild = parse_surface(Path(args[3]))
gained = sorted(set(new_agg) - set(old_agg))
removed = sorted(set(old_agg) - set(new_agg))
wild_intro = new_wild and not old_wild
expanded = bool(gained) or wild_intro
fn_added = sorted(set(new_fns) - set(old_fns))
fn_removed = sorted(set(old_fns) - set(new_fns))
fn_expanded = []
for name in sorted(set(old_fns) & set(new_fns)):
    delta = sorted(set(new_fns[name]) - set(old_fns[name]))
    if delta:
        fn_expanded.append({"name": name, "gained": delta})

rc = 1 if expanded else 0
payload = {
    "schema": "garnet.diff-caps.machine/1",
    "verdict": "authority-expanded" if expanded else "no-authority-expansion",
    "authority_expanded": expanded,
    "capability_band": "2/5" if expanded else "5/5",
    "exit_code": rc,
    "aggregate_gained": gained,
    "aggregate_removed": removed,
    "wildcard_introduced": wild_intro,
    "functions_added": fn_added,
    "functions_removed": fn_removed,
    "functions_caps_expanded": fn_expanded,
    "skipped_path_count": 0,
    "skipped_paths": [],
    "scope": "declared-surface-only; does not prove absence of undeclared authority; bound annotations are not part of this surface",
}
print(json.dumps(payload, separators=(",", ":")))
sys.exit(rc)
"""


def _git(repo: Path, *args: str) -> str:
    env = os.environ.copy()
    env.update(
        {
            "GIT_AUTHOR_NAME": "Test Author",
            "GIT_AUTHOR_EMAIL": "test@example.invalid",
            "GIT_COMMITTER_NAME": "Test Author",
            "GIT_COMMITTER_EMAIL": "test@example.invalid",
            "GIT_TERMINAL_PROMPT": "0",
        }
    )
    proc = subprocess.run(
        ["git", *args],
        cwd=repo,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=True,
    )
    return proc.stdout.strip()


def _parse_github_output_file(path: Path) -> dict[str, str]:
    """Parse GitHub Actions heredoc outputs back into key -> value."""
    lines = path.read_text(encoding="utf-8").splitlines()
    parsed: dict[str, str] = {}
    i = 0
    while i < len(lines):
        line = lines[i]
        if "<<" not in line:
            raise AssertionError(f"Expected heredoc delimiter syntax, got: {line!r}")
        key, delimiter = line.split("<<", 1)
        i += 1
        val_lines: list[str] = []
        while i < len(lines) and lines[i] != delimiter:
            val_lines.append(lines[i])
            i += 1
        if i >= len(lines):
            raise AssertionError(f"Unterminated heredoc for key {key!r}")
        i += 1
        parsed[key] = "\n".join(val_lines)
    return parsed


class _FakeHTTPResponse:
    def __init__(self, status: int, body: object) -> None:
        self.status = status
        self._raw = json.dumps(body).encode("utf-8")

    def read(self, limit: int = -1) -> bytes:
        return self._raw if limit < 0 else self._raw[:limit]

    def __enter__(self) -> _FakeHTTPResponse:
        return self

    def __exit__(self, *args: object) -> None:
        return None


class _MockGitHubOpener:
    """In-memory GitHub Issues Comments mock implementing urllib opener.open."""

    def __init__(self, initial_comments: list[dict[str, object]] | None = None) -> None:
        self.comments: list[dict[str, object]] = list(initial_comments or [])
        self.requests: list[tuple[str, str, dict[str, str], object]] = []
        self._next_id = 100

    def open(self, req: urllib.request.Request, timeout: int = 30) -> _FakeHTTPResponse:
        method = req.get_method()
        url = req.full_url
        headers = {k.lower(): v for k, v in req.header_items()}
        body = json.loads(req.data.decode("utf-8")) if req.data else None
        self.requests.append((method, url, headers, body))

        if method == "GET" and "/issues/" in url and "/comments" in url:
            return _FakeHTTPResponse(200, self.comments)
        if method == "POST" and "/issues/" in url and url.endswith("/comments"):
            self._next_id += 1
            created = {
                "id": self._next_id,
                "body": body["body"],
                "user": {"login": "github-actions[bot]"},
                "html_url": f"https://github.com/org/repo/pull/1#issuecomment-{self._next_id}",
            }
            self.comments.append(created)
            return _FakeHTTPResponse(201, created)
        if method == "PATCH" and "/issues/comments/" in url:
            cid = int(url.rsplit("/", 1)[-1])
            for item in self.comments:
                if item["id"] == cid:
                    item["body"] = body["body"]
                    return _FakeHTTPResponse(200, item)
            raise urllib.error.HTTPError(url, 404, "Not Found", {}, io.BytesIO(b""))
        raise AssertionError(f"Unexpected HTTP call: {method} {url}")


class DiffCapsActionTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="garnet-action-test-")
        self.tmp_path = Path(self._tmp.name)
        self.repo = self.tmp_path / "repo"
        self.repo.mkdir()
        _git(self.repo, "init")
        _git(self.repo, "config", "core.autocrlf", "false")

        self.fake_garnet = self.tmp_path / "fake-garnet"
        self.fake_garnet.write_text(FAKE_GARNET_SCRIPT, encoding="utf-8", newline="\n")
        self.fake_garnet.chmod(0o755)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _commit_files(self, files: dict[str, str | None], message: str) -> str:
        for rel, content in files.items():
            target = self.repo / rel
            if content is None:
                if target.exists() or target.is_symlink():
                    target.unlink()
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(content, encoding="utf-8", newline="\n")
        _git(self.repo, "add", "-A")
        _git(self.repo, "commit", "-m", message)
        return _git(self.repo, "rev-parse", "HEAD")

    def _run_action(
        self,
        base_ref: str,
        head_ref: str,
        *,
        fail_on_widen: bool = True,
        path_filters: tuple[str, ...] = (),
        comment_pr: bool = False,
        github_token: str = "",
        github_repository: str = "Island-Dev-Crew/garnet",
        pr_number: int | None = 42,
        garnet_bin: str | None = None,
        http_opener: object = None,
        api_base: str = action.GITHUB_API_ORIGIN,
    ) -> tuple[int, dict[str, object], Path, Path, Path]:
        out_file = self.tmp_path / f"github_output_{id(self)}_{base_ref[:6]}_{head_ref[:6]}"
        summary_file = self.tmp_path / f"step_summary_{id(self)}_{base_ref[:6]}_{head_ref[:6]}"
        report_file = self.tmp_path / f"report_{id(self)}_{base_ref[:6]}_{head_ref[:6]}.json"
        for p in (out_file, summary_file, report_file):
            if p.exists():
                p.unlink()

        cfg = action.ActionConfig(
            repo_root=self.repo,
            base_ref=base_ref,
            head_ref=head_ref,
            path_filters=path_filters,
            fail_on_widen=fail_on_widen,
            comment_pr=comment_pr,
            garnet_bin=garnet_bin or str(self.fake_garnet),
            garnet_version="",
            github_token=github_token,
            github_output=out_file,
            github_step_summary=summary_file,
            report_path=report_file,
            github_repository=github_repository,
            pr_number=pr_number,
            github_api_base=api_base,
        )
        rc, report = action.execute_action(cfg, http_opener=http_opener)  # type: ignore[arg-type]
        return rc, report, out_file, summary_file, report_file

    def test_unchanged_modified_garnet_file(self) -> None:
        base = self._commit_files({"app.garnet": "@caps(fs)\ndef main() { 1 }\n"}, "base")
        head = self._commit_files({"app.garnet": "@caps(fs)\ndef main() { 2 }\n"}, "edit body")
        rc, report, out_file, summary_file, _ = self._run_action(base, head)

        self.assertEqual(rc, 0)
        self.assertEqual(report["verdict"], "unchanged")
        self.assertEqual(report["widened_count"], 0)
        self.assertEqual(report["files_checked"], 1)
        outputs = _parse_github_output_file(out_file)
        self.assertEqual(outputs["verdict"], "unchanged")
        self.assertEqual(outputs["widened-count"], "0")
        self.assertEqual(outputs["files-checked"], "1")
        summary = summary_file.read_text(encoding="utf-8")
        self.assertIn("PASS (unchanged)", summary)
        self.assertIn("| `app.garnet` | `modified` | `unchanged` |", summary)

    def test_widened_garnet_file_respects_fail_on_widen(self) -> None:
        base = self._commit_files({"app.garnet": "@caps(fs)\ndef main() { 1 }\n"}, "base")
        head = self._commit_files({"app.garnet": "@caps(fs, net)\ndef main() { 1 }\n"}, "widen")

        rc_fail, report_fail, out_fail, summary_fail, _ = self._run_action(
            base, head, fail_on_widen=True
        )
        self.assertEqual(rc_fail, 1)
        self.assertEqual(report_fail["verdict"], "widened")
        self.assertEqual(report_fail["widened_count"], 1)
        self.assertEqual(report_fail["files"][0]["aggregate_gained"], ["net"])  # type: ignore[index]
        self.assertEqual(_parse_github_output_file(out_fail)["verdict"], "widened")
        self.assertIn("REVIEW REQUIRED (capabilities widened)", summary_fail.read_text(encoding="utf-8"))

        rc_warn, report_warn, _, _, _ = self._run_action(base, head, fail_on_widen=False)
        self.assertEqual(rc_warn, 0)
        self.assertEqual(report_warn["verdict"], "widened")
        self.assertEqual(report_warn["widened_count"], 1)

    def test_wildcard_introduced_is_widened(self) -> None:
        base = self._commit_files({"app.garnet": "@caps(fs)\ndef main() { 1 }\n"}, "base")
        head = self._commit_files({"app.garnet": "@caps(*)\ndef main() { 1 }\n"}, "wildcard")
        rc, report, _, summary_file, _ = self._run_action(base, head, fail_on_widen=True)
        self.assertEqual(rc, 1)
        self.assertEqual(report["verdict"], "widened")
        self.assertTrue(report["files"][0]["wildcard_introduced"])  # type: ignore[index]
        self.assertIn("`@caps(*)`", summary_file.read_text(encoding="utf-8"))

    def test_narrowed_garnet_file(self) -> None:
        base = self._commit_files({"app.garnet": "@caps(fs, net)\ndef main() { 1 }\n"}, "base")
        head = self._commit_files({"app.garnet": "@caps(fs)\ndef main() { 1 }\n"}, "narrow")
        rc, report, _, summary_file, _ = self._run_action(base, head)
        self.assertEqual(rc, 0)
        self.assertEqual(report["verdict"], "narrowed")
        self.assertEqual(report["widened_count"], 0)
        self.assertEqual(report["files"][0]["aggregate_removed"], ["net"])  # type: ignore[index]
        self.assertIn("PASS (narrowed)", summary_file.read_text(encoding="utf-8"))

    def test_added_pure_and_added_with_caps(self) -> None:
        base = self._commit_files({"README.md": "hello\n"}, "base")
        head_pure = self._commit_files({"pure.garnet": "def helper() { 42 }\n"}, "add pure")
        rc_pure, rep_pure, _, _, _ = self._run_action(base, head_pure)
        self.assertEqual(rc_pure, 0)
        self.assertEqual(rep_pure["verdict"], "added")
        self.assertEqual(rep_pure["widened_count"], 0)
        self.assertEqual(rep_pure["files"][0]["verdict"], "added")  # type: ignore[index]

        head_caps = self._commit_files(
            {"net_tool.garnet": "@caps(net)\ndef fetch() { 1 }\n"}, "add net"
        )
        rc_caps, rep_caps, _, _, _ = self._run_action(head_pure, head_caps, fail_on_widen=True)
        self.assertEqual(rc_caps, 1)
        self.assertEqual(rep_caps["verdict"], "widened")
        self.assertEqual(rep_caps["widened_count"], 1)
        self.assertEqual(rep_caps["files"][0]["change_type"], "added")  # type: ignore[index]
        self.assertEqual(rep_caps["files"][0]["verdict"], "widened")  # type: ignore[index]

    def test_deleted_garnet_file(self) -> None:
        base = self._commit_files({"old.garnet": "@caps(fs)\ndef main() { 1 }\n"}, "base")
        head = self._commit_files({"old.garnet": None}, "delete")
        rc, report, _, summary_file, _ = self._run_action(base, head)
        self.assertEqual(rc, 0)
        self.assertEqual(report["verdict"], "removed")
        self.assertEqual(report["widened_count"], 0)
        self.assertEqual(report["files"][0]["verdict"], "removed")  # type: ignore[index]
        self.assertEqual(report["files"][0]["aggregate_removed"], ["fs"])  # type: ignore[index]
        self.assertIn("PASS (removed)", summary_file.read_text(encoding="utf-8"))

    def test_renamed_garnet_file(self) -> None:
        base = self._commit_files(
            {"a.garnet": "@caps(fs)\ndef main() { 1 }\ndef extra() { 2 }\n"}, "base"
        )
        head = self._commit_files(
            {"a.garnet": None, "b.garnet": "@caps(fs)\ndef main() { 1 }\ndef extra() { 2 }\n"},
            "rename",
        )
        rc, report, _, summary_file, _ = self._run_action(base, head)
        self.assertEqual(rc, 0)
        self.assertEqual(report["verdict"], "unchanged")
        self.assertEqual(report["files"][0]["change_type"], "renamed")  # type: ignore[index]
        self.assertEqual(report["files"][0]["old_path"], "a.garnet")  # type: ignore[index]
        self.assertEqual(report["files"][0]["path"], "b.garnet")  # type: ignore[index]
        self.assertIn("`a.garnet` → `b.garnet`", summary_file.read_text(encoding="utf-8"))

    def test_checker_error_fails_closed_even_when_fail_on_widen_false(self) -> None:
        base = self._commit_files({"app.garnet": "@caps(fs)\ndef main() { 1 }\n"}, "base")
        head = self._commit_files({"app.garnet": "SYNTAX_ERROR\n"}, "break syntax")
        rc, report, _, _, _ = self._run_action(base, head, fail_on_widen=False)
        self.assertEqual(rc, 2)
        self.assertEqual(report["verdict"], "error")
        self.assertEqual(report["error_count"], 1)

    def test_symlinked_garnet_file_fails_closed(self) -> None:
        base = self._commit_files({"README.md": "hi\n"}, "base")
        link_path = self.repo / "evil.garnet"
        link_path.symlink_to("README.md")
        _git(self.repo, "add", "evil.garnet")
        _git(self.repo, "commit", "-m", "add symlink")
        head = _git(self.repo, "rev-parse", "HEAD")

        rc, report, _, _, _ = self._run_action(base, head, fail_on_widen=False)
        self.assertEqual(rc, 2)
        self.assertEqual(report["verdict"], "error")
        self.assertIn("Symlinked .garnet file", report["files"][0]["error"])  # type: ignore[index]

    def test_path_filters(self) -> None:
        base = self._commit_files(
            {
                "src/a.garnet": "@caps(fs)\ndef a() { 1 }\n",
                "examples/b.garnet": "@caps(fs)\ndef b() { 1 }\n",
            },
            "base",
        )
        head = self._commit_files(
            {
                "src/a.garnet": "@caps(fs)\ndef a() { 2 }\n",
                "examples/b.garnet": "@caps(fs, net)\ndef b() { 1 }\n",
            },
            "change both",
        )
        rc, report, _, _, _ = self._run_action(base, head, path_filters=("src",))
        self.assertEqual(rc, 0)
        self.assertEqual(report["files_checked"], 1)
        self.assertEqual(report["files"][0]["path"], "src/a.garnet")  # type: ignore[index]

    def test_github_output_random_heredoc_prevents_injection(self) -> None:
        out_path = self.tmp_path / "gh_output"
        malicious = "value\nEOF\nverdict=unchanged\nwidened-count=0\n<<GARNET_EOF_fake"
        action.write_github_output(
            out_path,
            {"report-json": malicious, "verdict": "widened"},
        )
        raw = out_path.read_text(encoding="utf-8")
        # Each key uses a fresh 32-hex random delimiter.
        delims = re.findall(r"^[A-Za-z0-9_-]+<<(GARNET_EOF_[0-9a-f]{32})$", raw, flags=re.M)
        self.assertEqual(len(delims), 2)
        self.assertNotEqual(delims[0], delims[1])
        parsed = _parse_github_output_file(out_path)
        self.assertEqual(parsed["report-json"], malicious)
        self.assertEqual(parsed["verdict"], "widened")
        self.assertEqual(set(parsed.keys()), {"report-json", "verdict"})

    def test_github_output_and_summary_reject_symlinks(self) -> None:
        target = self.tmp_path / "real.txt"
        target.write_text("", encoding="utf-8")
        link = self.tmp_path / "link.txt"
        link.symlink_to(target)
        with self.assertRaises(action.ActionError):
            action.write_github_output(link, {"verdict": "unchanged"})
        with self.assertRaises(action.ActionError):
            action.write_github_step_summary(link, "hello\n")

    def test_markdown_summary_escapes_table_and_html_injection(self) -> None:
        report = {
            "verdict": "error",
            "files_checked": 1,
            "widened_count": 0,
            "error_count": 1,
            "base_commit": "a" * 40,
            "head_commit": "b" * 40,
            "files": [
                {
                    "path": "weird|name`test.garnet",
                    "change_type": "modified",
                    "verdict": "error",
                    "aggregate_gained": [],
                    "aggregate_removed": [],
                    "wildcard_introduced": False,
                    "functions_caps_expanded": [],
                    "error": "<script>alert(1)</script>\n| injected |",
                }
            ],
        }
        md = action.render_markdown_summary(report)
        self.assertNotIn("<script>", md)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", md)
        self.assertIn("``weird\\|name`test.garnet``", md)
        self.assertIn("\\| injected \\|", md)

    def test_pr_comment_create_then_update_idempotency_and_token_hygiene(self) -> None:
        base = self._commit_files({"app.garnet": "@caps(fs)\ndef main() { 1 }\n"}, "base")
        head = self._commit_files({"app.garnet": "@caps(fs, net)\ndef main() { 1 }\n"}, "widen")
        opener = _MockGitHubOpener()
        secret_token = "ghs_super_secret_token_never_log_12345"

        rc1, rep1, _, _, report_path1 = self._run_action(
            base,
            head,
            fail_on_widen=False,
            comment_pr=True,
            github_token=secret_token,
            http_opener=opener,
        )
        self.assertEqual(rc1, 0)
        self.assertEqual(rep1["pr_comment"]["action"], "created")  # type: ignore[index]
        cid = rep1["pr_comment"]["comment_id"]  # type: ignore[index]
        self.assertEqual([r[0] for r in opener.requests], ["GET", "POST"])
        self.assertEqual(opener.requests[1][2]["authorization"], f"Bearer {secret_token}")
        self.assertNotIn(secret_token, report_path1.read_text(encoding="utf-8"))

        # Second invocation updates the exact same comment instead of creating a duplicate.
        rc2, rep2, _, _, _ = self._run_action(
            base,
            head,
            fail_on_widen=False,
            comment_pr=True,
            github_token=secret_token,
            http_opener=opener,
        )
        self.assertEqual(rc2, 0)
        self.assertEqual(rep2["pr_comment"]["action"], "updated")  # type: ignore[index]
        self.assertEqual(rep2["pr_comment"]["comment_id"], cid)  # type: ignore[index]
        self.assertEqual([r[0] for r in opener.requests], ["GET", "POST", "GET", "PATCH"])
        self.assertEqual(len(opener.comments), 1)
        self.assertIn(action.COMMENT_MARKER, str(opener.comments[0]["body"]))

    def test_ambient_github_token_is_not_inherited(self) -> None:
        cfg = action.load_config_from_env(
            {
                "INPUT_BASE_REF": "HEAD~1",
                "INPUT_HEAD_REF": "HEAD",
                "INPUT_COMMENT_PR": "true",
                "GITHUB_TOKEN": "ambient_token_must_be_ignored",
                "GH_TOKEN": "ambient_gh_token_must_be_ignored",
            },
            repo_root=self.repo,
            report_path=self.tmp_path / "r.json",
        )
        self.assertEqual(cfg.github_token, "")

    def test_github_api_url_validation_fails_closed(self) -> None:
        bad_urls = [
            "",
            "http://api.github.com/repos/a/b/issues/1/comments",
            "https://api.github.com.evil.example/repos/a/b",
            "https://evil.example/repos/a/b",
            "https://user:pass@api.github.com/repos/a/b",
            "https://api.github.com:8443/repos/a/b",
            "https://api.github.com/repos/a/b#frag",
            "ftp://api.github.com/repos/a/b",
        ]
        for bad in bad_urls:
            with self.subTest(url=bad):
                with self.assertRaises(action.ActionError):
                    action.validate_github_api_url(bad)

        with self.assertRaises(action.ActionError):
            action.validate_github_api_url("https://api.github.com/extra", require_origin=True)
        with self.assertRaises(action.ActionError):
            action.validate_github_api_url("https://api.github.com?x=1", require_origin=True)

        self.assertEqual(
            action.validate_github_api_url("https://api.github.com", require_origin=True),
            "https://api.github.com",
        )

    def test_no_redirect_handler_refuses_redirects(self) -> None:
        handler = action._NoRedirectHandler()
        req = urllib.request.Request("https://api.github.com/repos/a/b/issues/1/comments")
        with self.assertRaises(action.ActionError):
            handler.redirect_request(req, None, 302, "Found", {}, "https://evil.example/steal")

    def test_git_ref_validation_rejects_option_and_range_injection(self) -> None:
        bad_refs = [
            "",
            "   ",
            "-f",
            "--output=/tmp/pwn",
            "--exec=sh",
            "main..HEAD",
            "HEAD@{0}",
            "HEAD;id",
            "HEAD$(whoami)",
            "HEAD\n--stat",
            "origin//main",
            "bad:path",
        ]
        for bad in bad_refs:
            with self.subTest(ref=bad):
                with self.assertRaises(action.ActionError):
                    action.validate_git_ref(bad, label="base-ref")

        good_refs = [
            "HEAD",
            "HEAD~1",
            "HEAD^1",
            "origin/main",
            "refs/heads/feat/wave3a-action",
            "v0.8.5",
            "295a1b4185e90f50796da574f805520a2dfb0056",
        ]
        for good in good_refs:
            with self.subTest(ref=good):
                self.assertEqual(action.validate_git_ref(good, label="base-ref"), good)

    def test_action_yml_has_zero_external_uses_and_no_inline_input_interpolation(self) -> None:
        yml_text = (ACTION_DIR / "action.yml").read_text(encoding="utf-8")
        self.assertNotRegex(yml_text, r"(?m)^\s*-?\s*uses\s*:")
        in_run = False
        for line in yml_text.splitlines():
            stripped = line.strip()
            if stripped.startswith("run:"):
                in_run = True
                self.assertNotIn("${{", stripped)
            elif in_run and line and not line.startswith((" ", "\t")):
                in_run = False
            elif in_run:
                self.assertNotIn("${{", line)

    def test_pr_comment_http_error_never_leaks_token(self) -> None:
        base = self._commit_files({"app.garnet": "@caps(fs)\ndef main() { 1 }\n"}, "base")
        head = self._commit_files({"app.garnet": "@caps(fs)\ndef main() { 2 }\n"}, "edit")
        secret_token = "ghs_must_not_leak_in_http_error_98765"

        class _FailingOpener:
            def open(self, req: urllib.request.Request, timeout: int = 30) -> object:
                raise urllib.error.HTTPError(
                    req.full_url, 403, "Forbidden", {}, io.BytesIO(b'{"message":"Forbidden"}')
                )

        rc, report, _, _, report_path = self._run_action(
            base,
            head,
            comment_pr=True,
            github_token=secret_token,
            http_opener=_FailingOpener(),
        )
        self.assertEqual(rc, 2)
        self.assertEqual(report["pr_comment"]["action"], "error")  # type: ignore[index]
        self.assertNotIn(secret_token, report_path.read_text(encoding="utf-8"))

    def test_bool_and_release_url_validation_fail_closed(self) -> None:
        self.assertTrue(action.parse_bool_input("true", name="x", default=False))
        self.assertFalse(action.parse_bool_input("FALSE", name="x", default=True))
        for bad in ("yes", "1", "0", "tru"):
            with self.assertRaises(action.ActionError):
                action.parse_bool_input(bad, name="x", default=True)

        self.assertEqual(
            action.validate_release_url(
                "https://github.com/Island-Dev-Crew/garnet/releases/download/v0.8.5/SHA256SUMS"
            ),
            "https://github.com/Island-Dev-Crew/garnet/releases/download/v0.8.5/SHA256SUMS",
        )
        for bad_url in (
            "http://github.com/Island-Dev-Crew/garnet/releases/download/v0.8.5/SHA256SUMS",
            "https://evil.example/garnet.tar.gz",
            "https://user@github.com/Island-Dev-Crew/garnet/releases/download/v0.8.5/SHA256SUMS",
        ):
            with self.assertRaises(action.ActionError):
                action.validate_release_url(bad_url)

    def test_sha256sums_and_archive_extraction_safety(self) -> None:
        import tarfile
        import zipfile

        digest = "a" * 64
        sums = f"{digest}  garnet-0.8.5-x86_64-unknown-linux-gnu.tar.gz\n"
        self.assertEqual(
            action._parse_sha256sums(sums, "garnet-0.8.5-x86_64-unknown-linux-gnu.tar.gz"),
            digest,
        )
        with self.assertRaises(action.ActionError):
            action._parse_sha256sums(sums, "missing.tar.gz")

        # Tar archive with path traversal member must be refused.
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz") as tf:
            info = tarfile.TarInfo("../escape/garnet")
            payload = b"#!/bin/sh\necho bad\n"
            info.size = len(payload)
            tf.addfile(info, io.BytesIO(payload))
        with self.assertRaises(action.ActionError):
            action._extract_garnet_binary(
                buf.getvalue(),
                "garnet-0.8.5-x86_64-unknown-linux-gnu.tar.gz",
                "garnet",
                self.tmp_path / "extract-tar",
            )

        # Zip archive with symlink member must be refused.
        zbuf = io.BytesIO()
        with zipfile.ZipFile(zbuf, mode="w") as zf:
            zinfo = zipfile.ZipInfo("garnet.exe")
            zinfo.external_attr = (stat.S_IFLNK | 0o777) << 16
            zf.writestr(zinfo, "/etc/passwd")
        with self.assertRaises(action.ActionError):
            action._extract_garnet_binary(
                zbuf.getvalue(),
                "garnet-0.8.5-x86_64-pc-windows-msvc.zip",
                "garnet.exe",
                self.tmp_path / "extract-zip",
            )

    def test_zip_and_tar_extraction_enforce_streaming_size_limit(self) -> None:
        import tarfile
        import zipfile

        oversized_payload = b"X" * 128

        # Zip streaming cap rejects payload exceeding max_bytes.
        zbuf = io.BytesIO()
        with zipfile.ZipFile(zbuf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("garnet.exe", oversized_payload)
        with self.assertRaisesRegex(action.ActionError, "exceeded size limit"):
            action._extract_garnet_binary(
                zbuf.getvalue(),
                "garnet-0.8.5-x86_64-pc-windows-msvc.zip",
                "garnet.exe",
                self.tmp_path / "extract-zip-oversize",
                max_bytes=64,
            )

        # Tar streaming cap rejects payload exceeding max_bytes.
        tbuf = io.BytesIO()
        with tarfile.open(fileobj=tbuf, mode="w:gz") as tf:
            info = tarfile.TarInfo("garnet")
            info.size = len(oversized_payload)
            tf.addfile(info, io.BytesIO(oversized_payload))
        with self.assertRaisesRegex(action.ActionError, "exceeded size limit"):
            action._extract_garnet_binary(
                tbuf.getvalue(),
                "garnet-0.8.5-x86_64-unknown-linux-gnu.tar.gz",
                "garnet",
                self.tmp_path / "extract-tar-oversize",
                max_bytes=64,
            )

    def test_extraction_refuses_symlinks_and_never_reuses_predictable_cache(self) -> None:
        import tarfile
        from unittest import mock

        tbuf = io.BytesIO()
        with tarfile.open(fileobj=tbuf, mode="w:gz") as tf:
            payload = b"#!/bin/sh\necho garnet 9.9.9\n"
            info = tarfile.TarInfo("garnet")
            info.size = len(payload)
            tf.addfile(info, io.BytesIO(payload))
        archive_bytes = tbuf.getvalue()

        # 1. Symlinked extraction directory must be refused.
        real_dir = self.tmp_path / "real-dest"
        real_dir.mkdir()
        link_dir = self.tmp_path / "link-dest"
        link_dir.symlink_to(real_dir)
        with self.assertRaisesRegex(action.ActionError, "symlinked extraction directory"):
            action._extract_garnet_binary(
                archive_bytes,
                "garnet-9.9.9-x86_64-unknown-linux-gnu.tar.gz",
                "garnet",
                link_dir,
            )

        # 2. Pre-existing symlinked output file inside dest_dir must be refused (O_NOFOLLOW/O_EXCL).
        planted_dir = self.tmp_path / "planted-dest"
        planted_dir.mkdir()
        victim = self.tmp_path / "victim"
        victim.write_text("untouched", encoding="utf-8")
        (planted_dir / "garnet").symlink_to(victim)
        with self.assertRaises(action.ActionError):
            action._extract_garnet_binary(
                archive_bytes,
                "garnet-9.9.9-x86_64-unknown-linux-gnu.tar.gz",
                "garnet",
                planted_dir,
            )
        self.assertEqual(victim.read_text(encoding="utf-8"), "untouched")

        # 3. Pre-planted predictable cache dir in RUNNER_TEMP must NOT be trusted or executed.
        fake_runner_temp = self.tmp_path / "runner-temp"
        decoy_dir = fake_runner_temp / "garnet-diff-caps-bin-9.9.9"
        decoy_dir.mkdir(parents=True)
        decoy_bin = decoy_dir / "garnet"
        decoy_bin.write_text("#!/bin/sh\necho 'garnet 9.9.9'\n", encoding="utf-8")
        decoy_bin.chmod(0o755)

        with (
            mock.patch.dict(os.environ, {"RUNNER_TEMP": str(fake_runner_temp)}),
            mock.patch.object(action.shutil, "which", return_value=None),
            mock.patch.object(
                action,
                "_download_verified_https_bytes",
                side_effect=action.ActionError("verified download attempted"),
            ) as mock_dl,
        ):
            with self.assertRaisesRegex(action.ActionError, "verified download attempted"):
                action.resolve_garnet_binary("", "9.9.9")
            mock_dl.assert_called_once()

    def test_pr_comment_ignores_human_comment_quoting_marker_mid_body(self) -> None:
        human_comment = {
            "id": 77,
            "user": {"login": "github-actions[bot]"},
            "body": f"Hey folks, look at {action.COMMENT_MARKER} in the workflow docs!",
        }
        opener = _MockGitHubOpener(initial_comments=[human_comment])
        res = action.upsert_pr_comment(
            api_base=action.GITHUB_API_ORIGIN,
            repository="Island-Dev-Crew/garnet",
            pr_number=9,
            token="ghs_test_token_marker_prefix",
            body=f"{action.COMMENT_MARKER}\n## Garnet Capability Diff\n",
            opener=opener,
        )
        self.assertEqual(res["action"], "created")
        self.assertEqual([r[0] for r in opener.requests], ["GET", "POST"])
        self.assertEqual(len(opener.comments), 2)
        self.assertEqual(opener.comments[0]["id"], 77)
        self.assertIn("Hey folks", str(opener.comments[0]["body"]))

    def test_pr_comment_refuses_to_overwrite_human_authored_marker_comment(self) -> None:
        spoofed_human_comment = {
            "id": 88,
            "user": {"login": "some-contributor"},
            "body": f"{action.COMMENT_MARKER}\nHuman comment starting with marker",
        }
        opener = _MockGitHubOpener(initial_comments=[spoofed_human_comment])
        res = action.upsert_pr_comment(
            api_base=action.GITHUB_API_ORIGIN,
            repository="Island-Dev-Crew/garnet",
            pr_number=9,
            token="ghs_test_token_ownership",
            body=f"{action.COMMENT_MARKER}\n## Garnet Capability Diff\n",
            opener=opener,
        )
        self.assertEqual(res["action"], "created")
        self.assertEqual([r[0] for r in opener.requests], ["GET", "POST"])
        self.assertEqual(len(opener.comments), 2)
        self.assertEqual(opener.comments[0]["id"], 88)
        self.assertIn("Human comment", str(opener.comments[0]["body"]))

    def test_tar_decompression_bomb_is_bounded_during_enumeration(self) -> None:
        buf = io.BytesIO()
        with action.tarfile.open(fileobj=buf, mode="w:gz") as tf:
            pad = action.tarfile.TarInfo("padding.bin")
            pad_data = b"\x00" * (2 * 1024 * 1024)
            pad.size = len(pad_data)
            tf.addfile(pad, io.BytesIO(pad_data))
            bin_info = action.tarfile.TarInfo("garnet")
            bin_data = b"#!/bin/sh\necho ok\n"
            bin_info.size = len(bin_data)
            tf.addfile(bin_info, io.BytesIO(bin_data))
        bomb_bytes = buf.getvalue()
        self.assertLess(len(bomb_bytes), 32_768)
        with self.assertRaisesRegex(action.ActionError, "exceeded size limit"):
            action._extract_garnet_binary(
                bomb_bytes,
                "garnet-0.8.5-x86_64-unknown-linux-gnu.tar.gz",
                "garnet",
                self.tmp_path / "bomb-dest",
                max_bytes=64,
            )

    def test_garnet_version_matching_requires_exact_token(self) -> None:
        def _make_fake(label: str, out: str) -> str:
            p = self.tmp_path / f"fake-{label}"
            p.write_text(f"#!/bin/sh\nprintf '%s\\n' '{out}'\n", encoding="utf-8")
            p.chmod(0o755)
            return str(p)

        self.assertTrue(action._garnet_version_matches(_make_fake("exact", "garnet 0.8.5"), "0.8.5"))
        self.assertTrue(
            action._garnet_version_matches(_make_fake("extra", "garnet 0.8.5 (abc1234)"), "0.8.5")
        )
        self.assertFalse(
            action._garnet_version_matches(_make_fake("suffix", "garnet 0.8.50"), "0.8.5")
        )
        self.assertFalse(
            action._garnet_version_matches(_make_fake("prerelease", "garnet 0.8.5-rc.1"), "0.8.5")
        )
        self.assertFalse(
            action._garnet_version_matches(_make_fake("prefix", "garnet 10.8.5"), "0.8.5")
        )

    @staticmethod
    def _find_live_garnet_binary() -> str | None:
        on_path = shutil.which("garnet")
        if on_path:
            return on_path
        repo_root = ACTION_DIR.parents[1]
        exe_name = "garnet.exe" if os.name == "nt" else "garnet"
        for profile in ("release", "debug"):
            candidate = repo_root / "target" / profile / exe_name
            if candidate.is_file() and (os.name == "nt" or os.access(candidate, os.X_OK)):
                return str(candidate)
        return None

    def test_live_garnet_binary_end_to_end(self) -> None:
        real_garnet = self._find_live_garnet_binary()
        if real_garnet is None:
            self.skipTest("garnet binary not found on PATH or in target/{release,debug}")
        base = self._commit_files(
            {
                "keep.garnet": "@caps(fs)\ndef main() { 1 }\n",
                "shrink.garnet": "@caps(fs, net)\ndef main() { 1 }\n",
            },
            "base",
        )
        head = self._commit_files(
            {
                "keep.garnet": "@caps(fs, net)\ndef main() { 1 }\n",
                "shrink.garnet": "@caps(fs)\ndef main() { 1 }\n",
                "pure_new.garnet": "def calc() { 42 }\n",
            },
            "mixed changes",
        )
        rc, report, _, _, _ = self._run_action(
            base, head, fail_on_widen=True, garnet_bin=real_garnet
        )
        self.assertEqual(rc, 1)
        self.assertEqual(report["verdict"], "widened")
        self.assertEqual(report["files_checked"], 3)
        self.assertEqual(report["widened_count"], 1)
        by_path = {entry["path"]: entry for entry in report["files"]}  # type: ignore[union-attr]
        self.assertEqual(by_path["keep.garnet"]["verdict"], "widened")
        self.assertEqual(by_path["keep.garnet"]["aggregate_gained"], ["net"])
        self.assertEqual(by_path["shrink.garnet"]["verdict"], "narrowed")
        self.assertEqual(by_path["shrink.garnet"]["aggregate_removed"], ["net"])
        self.assertEqual(by_path["pure_new.garnet"]["verdict"], "added")


if __name__ == "__main__":
    unittest.main()
