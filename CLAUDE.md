# CLAUDE.md - Garnet Claude Code Operating Brief

Claude Code must treat this file as a bridge into Garnet's live project truth,
not as the primary source of truth. Git state, current docs, and fresh
verification output outrank every historical handoff. If this file disagrees
with `git` or a current reporter, trust `git`/the reporter and fix this file.

## First Read

Before editing, read:

1. `CURRENT_STATE.md` — reviewer/contributor orientation.
2. `CHANGELOG.md` — the canonical, same-PR release ledger; its Unreleased
   section is the live frontier.
3. The newest `F_Project_Management/W_TRUST/LANDING_ARC_*_REGISTER_SWEEP_*.md` —
   the finding register.
4. Root `AGENTS.md` and the nearest subsystem `AGENTS.md` before edits.

Historical, dated June 2026, and not current: `F_Project_Management/GARNET_POST_0_8_1_SYSTEM_HANDOFF.md`,
`F_Project_Management/GARNET_v0_8_1_PLAN.md` and
`F_Project_Management/AGENT_COORDINATION_LEDGER.md`. Live git state and open
PRs outrank all three.

## Current Repository Truth

Verify with `git` before relying on any line here.

- **Latest tagged release: `v0.8.5`** (annotated tag → commit `c0824937`,
  2026-12-05). `v0.8.4` (`6da57732`), `v0.8.3` (`2ada7881`), `v0.8.2` (`f25ffb5`), `v0.8.1` (`8107c01`), `v0.8.0` (`cc165e8`) and
  `v0.4.2`/`v0.5.0` precede it.
- **Binary status:** the `v0.8.5` Release ships **`garnet-0.8.5-*` CLI
  binaries (not code-signed; checksums in a GPG-signed `SHA256SUMS`)**: Linux
  x86_64 and ARM64 `.deb`/`.rpm`/tarballs (glibc 2.34+), macOS arm64/x86_64 tarballs and a Windows x86_64 zip, plus a CycloneDX SBOM and a
  GPG-signed `SHA256SUMS.asc` (public key in `docs/garnet-release-signing.pub.asc`,
  fpr `7431…CD50`; `v0.8.1` and `v0.8.2` are signed by `04D5…6ED1`; verify per `docs/release-signing.md`). The older `v0.8.0` tag
  still carries the `garnet-0.5.0-*` build. Still research-grade, not production/1.0.
- **Remotes:** `origin` = `Island-Dev-Crew/garnet` (main). Since #571, PRs open
  from same-repo branches on origin; `fork` = `Navigata1/garnet` has read access
  only.
- Garnet is a **research-grade prototype (v0.x.x), not production / 1.0.**

## Boot Verification

Run this before any edit:

```sh
cd /Users/IDC2.5/Desktop/Garnet
git fetch --prune origin
git fetch --prune fork
git status --short --branch
git remote -v
git log --oneline --decorate --max-count=12 origin/main
gh pr list --repo Island-Dev-Crew/garnet --state open --json number,title,headRefName,isDraft,mergeStateStatus,url --limit 50
```

For any dogfood archive you depend on, verify its manifest before citing it.

## Work Selection

Do not hardcode the next slice from this file. Choose it from open PR state, the
CHANGELOG Unreleased section, the newest register sweep and the goal ledger
(`.dogfood/goal.json`) after the boot verification above. The June plan,
handoff and coordination ledger are historical. The cut act and release tags are **Jon-owned** — never push
a tag autonomously.

## Mandatory Discipline

- Verify git state and manifests before edits.
- One slice per PR; narrow and evidence-backed. Branch from fresh `origin/main`.
- Red tests before behavior changes; run focused tests before full verification.
- **"Enforced" only means a deterministic trap proven by test.** Never call a
  generated policy "enforced"; never call the S114 red-team "independent."
- Preserve the named-deferred fences: `@bounded` (Wasmtime fuel), memory, time,
  `@mailbox`, and macOS/Windows OS-sandbox application remain
  declared-not-enforced; only `@caps` + `@max_depth` are enforced (both
  backends), with seccomp applied on **Linux only**. "`@caps` is enforced"
  means exactly this and no more: at check time, the propagator rejects an
  undeclared capability along a **named** call chain (cycles included) from
  an **annotated** function; at run time, the **twenty-four gated host-authority
  primitives** require the program entry's declared budget, and the other 60
  registry rows carry no runtime gate (58 need no capability, 2 are
  unbridged). `garnet run` does not invoke the checker.
  The normative fence is
  `C_Language_Specification/GARNET_CAPABILITY_ENFORCEMENT_SCOPE.md`; do not
  restate the claim wider than that file does.
- **Four integrity rules:** (1) a PR may not modify the gate it merges under
  (CI / dogfood skill / diff-caps thresholds / capability-manifest standard
  / `scripts/garnet_github_*` changes are **human-merge-only**); (2) **authority
  widening is gated, never guessed**: a change that widens the program-wide
  declared capability surface, or introduces a wildcard, fails the gate and
  cannot merge without a human ruling; a function-level gain is shown to the
  reviewer for review; the gate reads declared authority only and never claims
  undeclared authority is absent (Jon's wording, 2026-09-23); (3) every
  autonomous merge records agent / model / gate-version; (4) the release **tag
  stays Jon's**.
- Update docs / conformance / dogfood / CHANGELOG ledgers when readiness changes.
- Copy durable evidence to `/Users/IDC2.5/Desktop/dogfood/` and reseal manifests
  when a dogfood bundle is part of the deliverable; do not leave it only in
  `/tmp`.
- If anything fails, report the command, failure, and last known good state.

## Standard Verification Ladder

Focused (per slice):

```sh
cargo fmt --all -- --check
git diff --check
cargo test --workspace --no-fail-fast        # or the crates the slice touches
python3 scripts/garnet_v0_8_1_release_readiness.py --gate
```

Trust-kernel anti-rot gates (when the slice touches the trust spine or evidence):

```sh
python3 scripts/garnet_red_team_status.py --gate
python3 scripts/garnet_evidence_integrity_status.py --gate
python3 scripts/garnet_ultrapunch_dossier_status.py --gate
python3 scripts/garnet_domain_proof_artifacts_status.py --gate
python3 scripts/garnet_academic_evidence_status.py --gate
```

Full:

```sh
cargo clippy --workspace --all-targets -- -D warnings
cargo test --workspace --no-fail-fast
RUSTDOCFLAGS='-D warnings' cargo doc --workspace --no-deps
cargo audit
cargo deny --all-features check
```
