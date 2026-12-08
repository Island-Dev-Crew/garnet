#!/usr/bin/env python3
"""Tests for the idiomatic Garnet corpus harness (S57)."""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("garnet_idiomatic_corpus.py")
SPEC = importlib.util.spec_from_file_location("garnet_idiomatic_corpus", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
corpus = importlib.util.module_from_spec(SPEC)
sys.modules["garnet_idiomatic_corpus"] = corpus
SPEC.loader.exec_module(corpus)

ROOT = Path(__file__).resolve().parents[1]


def _garnet() -> Path | None:
    env = os.environ.get("GARNET_CLI")
    if env is not None and env != "":
        return Path(env)
    exe = "garnet.exe" if sys.platform.startswith("win") else "garnet"
    found = [ROOT / "target" / p / exe for p in ("release", "debug")]
    found = [p for p in found if p.exists()]
    return max(found, key=lambda p: p.stat().st_mtime) if found else None


def _case_by_file(relpath: str) -> corpus.IdiomaticCase:
    matches = [c for c in corpus.CORPUS if c.file == relpath]
    assert len(matches) == 1, f"expected 1 corpus entry for {relpath}, found {len(matches)}"
    return matches[0]


class PureLogicTests(unittest.TestCase):
    def test_corpus_files_exist_and_are_idiomatic_dir(self) -> None:
        self.assertEqual(len(corpus.CORPUS), 4)
        files = [c.file for c in corpus.CORPUS]
        self.assertEqual(len(files), len(set(files)))
        for expected in (
            "examples/idiomatic/typed_errors.garnet",
            "examples/idiomatic/state_machine.garnet",
            "examples/idiomatic/defer_cleanup.garnet",
            "examples/idiomatic/unless_until_guard.garnet",
        ):
            self.assertIn(expected, files)
        for c in corpus.CORPUS:
            self.assertTrue((ROOT / c.file).exists(), c.file)
            self.assertIn("examples/idiomatic/", c.file)

    def test_pass_requires_clean_check_and_expected_run(self) -> None:
        c = _case_by_file("examples/idiomatic/typed_errors.garnet")
        r = corpus.evaluate_case(c, 0, "2 functions checked, 0 diagnostics", 0, "handled\nfound: y")
        self.assertTrue(r.passed)

    def test_check_with_diagnostics_is_not_idiomatic(self) -> None:
        c = _case_by_file("examples/idiomatic/typed_errors.garnet")
        # A non-zero diagnostic count fails the idiomatic bar even if it ran.
        for cout in ("1 diagnostics", "10 diagnostics", "20 diagnostics"):
            r = corpus.evaluate_case(c, 0, cout, 0, "handled\nfound: y")
            self.assertFalse(r.check_clean, cout)
            self.assertFalse(r.passed, cout)

    def test_wrong_run_output_fails(self) -> None:
        c = _case_by_file("examples/idiomatic/typed_errors.garnet")
        r = corpus.evaluate_case(c, 0, "0 diagnostics", 0, "nope")
        self.assertFalse(r.run_ok)

    def test_defer_cleanup_enforces_lifo_order_and_forbids_unreachable(self) -> None:
        c = _case_by_file("examples/idiomatic/defer_cleanup.garnet")
        good = "body\ncleanup-first\ncleanup-last\n=> 0\n"
        self.assertTrue(corpus.evaluate_case(c, 0, "0 diagnostics", 0, good).passed)

        # Reversed teardown order violates LIFO and must fail.
        wrong_order = "body\ncleanup-last\ncleanup-first\n=> 0\n"
        r_order = corpus.evaluate_case(c, 0, "0 diagnostics", 0, wrong_order)
        self.assertFalse(r_order.run_ok)
        self.assertFalse(r_order.passed)

        # Printing unreachable code after early return must fail.
        leaked = "body\ncleanup-first\ncleanup-last\nnot reached\n=> 0\n"
        r_forbid = corpus.evaluate_case(c, 0, "0 diagnostics", 0, leaked)
        self.assertFalse(r_forbid.run_ok)
        self.assertFalse(r_forbid.passed)
        self.assertIn("forbidden", r_forbid.detail)

    def test_unless_until_guard_enforces_exact_sequence_and_trailing_ready(self) -> None:
        c = _case_by_file("examples/idiomatic/unless_until_guard.garnet")
        good = "not ready\nattempt: 1\nattempt: 2\nready\n=> 0\n"
        self.assertTrue(corpus.evaluate_case(c, 0, "0 diagnostics", 0, good).passed)

        # Missing the final "ready" line must fail even though "ready" is a substring of "not ready".
        missing_ready = "not ready\nattempt: 1\nattempt: 2\n=> 0\n"
        self.assertFalse(corpus.evaluate_case(c, 0, "0 diagnostics", 0, missing_ready).run_ok)

        # Out-of-order attempts must fail.
        swapped = "not ready\nattempt: 2\nattempt: 1\nready\n=> 0\n"
        self.assertFalse(corpus.evaluate_case(c, 0, "0 diagnostics", 0, swapped).run_ok)

        # Superstring line must not satisfy exact attempt line.
        superstring = "not ready\nattempt: 10\nattempt: 2\nready\n=> 0\n"
        self.assertFalse(corpus.evaluate_case(c, 0, "0 diagnostics", 0, superstring).run_ok)

    def test_vm_parity_and_failure_are_checked(self) -> None:
        c = _case_by_file("examples/idiomatic/defer_cleanup.garnet")
        good = "body\ncleanup-first\ncleanup-last\n=> 0\n"
        self.assertTrue(
            corpus.evaluate_case(c, 0, "0 diagnostics", 0, good, vm_code=0, vm_out=good).passed
        )
        # CRLF parity from Windows runners normalizes cleanly.
        self.assertTrue(
            corpus.evaluate_case(
                c, 0, "0 diagnostics", 0, good, vm_code=0, vm_out=good.replace("\n", "\r\n")
            ).passed
        )
        # Non-zero VM exit fails.
        r_exit = corpus.evaluate_case(c, 0, "0 diagnostics", 0, good, vm_code=1, vm_out=good)
        self.assertFalse(r_exit.run_ok)
        self.assertIn("vm", r_exit.detail)
        # Divergent VM output fails even if expected lines are present.
        r_div = corpus.evaluate_case(
            c, 0, "0 diagnostics", 0, good, vm_code=0, vm_out=good + "extra\n"
        )
        self.assertFalse(r_div.run_ok)
        self.assertIn("vm", r_div.detail)

    def test_render_markdown_summary_counts_all_cases(self) -> None:
        results = [
            corpus.CaseResult(c.file, c.idiom, True, True, True, "ok") for c in corpus.CORPUS
        ]
        md = corpus.render_markdown(results)
        self.assertIn("**4/4 idiomatic programs clean + running.**", md)

    def test_invalid_explicit_garnet_cli_fails_instead_of_skipping(self) -> None:
        with tempfile.TemporaryDirectory(prefix="garnet-missing-cli-") as td:
            missing = str(Path(td) / "missing-garnet")
            env = dict(os.environ)
            env["GARNET_CLI"] = missing
            proc = subprocess.run(
                [sys.executable, "-I", str(Path(__file__).resolve()), "LiveCorpusTests"],
                env=env,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=30,
            )
        self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        combined = proc.stdout + proc.stderr
        self.assertNotIn("skipped", combined.lower())
        self.assertIn("GARNET_CLI", combined)


@unittest.skipUnless(_garnet() is not None, "garnet CLI not built")
class LiveCorpusTests(unittest.TestCase):
    def _require_garnet(self) -> Path:
        garnet = _garnet()
        self.assertIsNotNone(garnet)
        assert garnet is not None
        if not garnet.is_file():
            self.fail(f"explicit GARNET_CLI does not exist or is not a file: {garnet}")
        return garnet

    def test_all_idiomatic_programs_clean_and_run(self) -> None:
        garnet = self._require_garnet()
        proc = subprocess.run(
            [sys.executable, "-I", str(SCRIPT), "--garnet", str(garnet), "--format", "json"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        payload = json.loads(proc.stdout)
        rows = payload["corpus"]
        self.assertEqual(len(rows), 4)
        self.assertEqual(
            [r["file"] for r in rows],
            [c.file for c in corpus.CORPUS],
        )
        for row in rows:
            self.assertTrue(row["check_clean"], row)
            self.assertTrue(row["run_ok"], row)
            self.assertTrue(row["passed"], row)

    def test_markdown_reports_four_of_four(self) -> None:
        garnet = self._require_garnet()
        proc = subprocess.run(
            [sys.executable, "-I", str(SCRIPT), "--garnet", str(garnet), "--format", "md"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("**4/4 idiomatic programs clean + running.**", proc.stdout)


if __name__ == "__main__":
    unittest.main()
