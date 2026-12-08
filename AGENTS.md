# AGENTS.md — Garnet Runtime Documentation Contract

## Documentation First

Treat every `AGENTS.md` file as part of Garnet's runtime documentation contract, not as optional contributor notes. Garnet is an agent-native language platform; long-horizon agents must be able to recover local intent, invariants, and "what not to break" from files that live beside the code they govern.

This repo uses a documentation hierarchy:

- `/AGENTS.md` owns repo-wide rules, the contract index, and cross-cutting architecture.
- `/docs/AGENTS.md` owns public website navigation, demonstrations, installation and visual preferences.
- Crate-level `AGENTS.md` files own implementation contracts for each Rust crate.
- Spec and project-management `AGENTS.md` files distinguish normative language truth from episodic handoff history.
- Template docs under `garnet-cli/templates/` define what new Garnet projects should teach agents by default.

The closer the doc is to the code, the more concrete it should be. Parent docs explain boundaries and stable seams; child docs explain local behavior, invariants, tests, and update rules.

## Memory-Kind Mapping

Garnet's own memory taxonomy applies to the repository:

- Working memory: current task plans, local run notes, and active PR descriptions.
- Episodic memory: handoffs, verification logs, release notes, and dated project-state files.
- Semantic memory: language specs, architecture docs, research papers, and public README/FAQ material.
- Procedural memory: `AGENTS.md`, contribution rules, test ladders, commands, and repeatable workflows.

A stable workflow that changes agent behavior belongs in procedural memory, not only in a chat transcript or a maintainer's head.

## Lane 0 Truth-Freeze Gate

`python3 -I scripts/garnet_lane0_truth_freeze_status.py --gate` is the machine
authority for the Lane 0 first-parent archive and U-18 resume contract. It
derives the archived PR order and full squash-main SHAs from local Git history,
then checks the materialized P7/P7-T1..P7-T4 references and rejects stale
P8/P9/P10 resume pointers. Run
`python3 -I scripts/test_garnet_lane0_truth_freeze_status.py` after changing the
checkpoint, its locked P0 gates, or the mission SOTU renderer. This gate reads
only the local checkout; it must not read a fork's main branch or ambient
credentials.

## Rust MSRV Contract

Cargo `rust-version = "1.95"` is the single workspace MSRV. Every active
workspace member inherits that value; the excluded Studio backend and parser
fuzz workspace declare it directly. Ordinary CI jobs other than Clippy
continue to track moving stable, while the existing required CI and Studio
contexts also compile under exact Rust 1.95.0. The `clippy` job is pinned to
Rust 1.98.0 because it enforces `-D warnings`; changing that compiler is a
reviewed workflow-policy change rather than an ambient toolchain event. Do not
add a `rust-toolchain.toml` pin or raise the floor without updating every
active manifest, current public/contributor surface, the existing required
workflow checks, and this contract in one Jon-reviewed change.

Run `python3 -I scripts/test_garnet_msrv_status.py` and
`python3 -I scripts/garnet_msrv_status.py --gate` after changing a Rust
manifest, current MSRV wording, or the exact-floor workflow wiring. This gate
is stdlib-only: its narrow workflow projector accepts only the canonical
job/matrix/step shape needed by the MSRV contract and rejects ambiguous YAML
features or indentation. Comments, disabled steps, or commands in another job
do not satisfy it. The broader repository workflow-policy gates continue to
use their separately pinned typed-YAML boundary.

## Governance and Action Integrity

Every external `uses:` entry in `.github/workflows/` is pinned to a reviewed
full 40-character commit in
`.github/rulesets/external-action-pins.json`. Run
`python3 -I scripts/test_garnet_workflow_action_integrity_status.py` and
`python3 -I scripts/garnet_workflow_action_integrity_status.py --gate` after
changing a workflow or action pin. Pin updates are manual trust-kernel changes:
resolve the exact upstream tag or branch, record the peeled commit and source
ref in the manifest, update every use, preserve the immutable-action and Node
runtime gates, attach a W_TRUST review companion with fresh cross-OS evidence,
and leave the PR for Jon's merge. Comments and mutable tags are not authority.

The Jon-only governance exception covers the entire `scripts/garnet_github_*`
family, not a filename allowlist. Those transport, projection, and live-policy
scripts govern the merge boundary itself and must never auto-merge, inherit an
ambient credential, or print/persist a credential.

The rolling trust-kernel review gate preserves exact reviewed bytes across
post-review merge topology. A merge parent outside the reviewed lineage is
admissible only when both the merge's complete trust-kernel snapshot and its
SHA-256 byte digest equal those at `reviewed_head`; an unequal snapshot or
digest remains red. This topology rule does not extend review coverage over
the outside parent and does not relax transient-touch checks on the reviewed
lineage. Run `python3 -I scripts/test_garnet_trust_kernel_review_status.py`
after changing the walk or its trust-snapshot identity.

The trigger surface prefers prefixes to file lists. `garnet-cli/src/` is
covered whole, like its peer enforcement crates: enumerating that crate file by
file left the capability walk, the manifest/Ed25519 verifier and the MCP host
outside review (H3-02). The script entries that remain enumerated are the
required-context producers that escape the `scripts/garnet_` naming prefix, and
`TrustSurfaceCoverageTests` re-derives that set from
`.github/rulesets/garnet-main.json` plus `required-context-producers.json`, so a
new producer whose path is named literally in a required-context workflow and
lies outside the surface fails the suite rather than merging unreviewed. That
derivation scans literal path tokens in workflow text; it does not compute the
import or wrapper closure of a producer, so a helper a producer invokes without
naming it in the workflow is covered only if an existing prefix or exact entry
already reaches it (`scripts/smoke_garnet_web_pwa_offline.mjs` is, through the
`scripts/smoke_garnet_` prefix; `scripts/render_garnet_promo_video.mjs`, run by
the strict agentic matrix, is not) — such helpers are not discovered
automatically.
Never narrow the surface to make a PR green.

Widening the surface is only safe because the surface is versioned. A sealed
landed marker binds the trust subset of its landing edge, so it is verified
under the surface that was in force when it landed, and that is provenance:
each version after v1 has an era stone
(`F_Project_Management/W_TRUST/eras/<vN>.era.json`) laid by the change that
introduced it, a landing's surface is the latest stone introduced at or before
it on main's first-parent history, and a landing before every stone is v1. No
copy of the gate script is ever read — six designs were rejected by review
(two trusted a declaration or a pin, four read the copy) and are recorded in
the rolling-review contract. The ledger directory is on the trust surface;
stone history is append-only on main and on every candidate edge, judged with
renames disabled; a declared marker `trust_surface` may only agree with the
era in force; an explicit non-version value (including `null`) is a finding;
a `merged_commit` registered twice is a finding; every failure — an unreadable ledger included — resolves to the
current (widest, therefore strictest) surface, and absence is only ever a
verified empty listing. Each stone records the digest of its version's
tuples. Inside every gate run the live label, the tuples the classifier uses
(the registered entry, not the alias constants), that entry's digest against
its stone, and the latest stone in the candidate tree must agree, so a copy
that widens any of them — even the entry and the aliases together — without
laying a new stone cannot run green. Custody of an existing stone is checked
on every parent edge of every candidate commit, merges included; a stone the
candidate itself introduces may be authored across its own commits. To widen: add a `TRUST_SURFACES` version, bump
`CURRENT_TRUST_SURFACE`, and lay the version's stone in the same change; then
re-run `python3 -I scripts/test_garnet_trust_kernel_review_status.py`, which
lands a v2 marker, lays a v3 stone and verifies the registry green.

## Dogfood PR-Body Evidence Contract

`scripts/check_dogfood_pr_body.py` accepts the legacy Desktop dogfood bundle
heading and the Evidence bundle heading. When both occur as real Markdown
headings, the first one in document order is authoritative; configuration
tuple order must not override document order. Keep regression fixtures for
both heading orders. Run `python3 -I scripts/test_check_dogfood_pr_body.py`
after changing the checker or this contract.

Three rules bind how the checker reads a body. A required heading matches only
when its heading text equals the contract heading exactly after trailing
whitespace is stripped (`### Current truth — none stated` is not
`### Current truth`). A section ends at the next heading of the same or higher
level, so a `## ` closes an open `### ` section and a checked item under a
later `## ` never counts for it. A checked item counts as evidence only when it
carries a token a reviewer can recompute: a command, path, or value in
backticks, a repo path, a 7–40 hex SHA, an `https://` URL, a `#PR` reference,
or a numeric result; Remote verification also accepts the named CI/PR check
with its expected status, and the evidence bundle also accepts a named artifact
and where it lives. The merged bodies of #545 and #546 live under
`scripts/fixtures/dogfood_pr_bodies/` as positive fixtures that must keep
passing. The `git diff` the checker runs is bounded at 30 s and fails closed.

The checker guards itself: `scripts/check_dogfood_pr_body.py` and its test are
readiness-sensitive paths, so a change to the producer of the required
`PR dogfood evidence` context must carry that evidence. Both are trust-kernel
paths as well, so such a change also needs a structured review record.

## Agentic Dogfood Matrix Child Environment

`scripts/run_agentic_dogfood_matrix.py` starts every process through `run()`,
which builds the environment with `child_environment()`. No probe, and no
process a probe starts, sees the caller's variables for the interpreters the
checks run in: every `PYTHON*`, `NODE_*` and `BASH*` variable (an exported bash
function is `BASH_FUNC_<name>%%`), plus the unprefixed names bash reads at
startup that change what runs: `ENV`, `SHELLOPTS`, `POSIXLY_CORRECT`,
`POSIX_PEDANTIC`, `SSH_CLIENT` and `SSH2_CLIENT`. Children get
`PYTHONNOUSERSITE=1`, the runner's own UTF-8 mode as `PYTHONUTF8`, and
`/dev/null` as standard input, and `Probe.env` applies last. Start processes
only through `run()`, and keep `assert` out of the runner's own logic. Outside
this rule, and the caller's: variables the interpreters read while running, such
as `CDPATH`; build and version-control configuration (`RUSTC_WRAPPER`, cargo
runners, `CARGO_*`, `GIT_*`); configuration files under `HOME`, including a
login shell's profile; `PATH`; native-library loading (`LD_PRELOAD`, `DYLD_*`,
`OPENSSL_CONF`); installed tools; the runner's own interpreter; and, on Windows,
the environment inside WSL. WSL takes a Windows variable only when `WSLENV`
names it (and `PATH` by default), so a removed variable cannot cross, and
`PYTHONNOUSERSITE` and `PYTHONUTF8` cross only when the caller's `WSLENV` names
them. Run
`python3 scripts/test_run_agentic_dogfood_matrix.py` after changing the runner.

## WV-6 / WV-7 Acceptance Gates

`F_Project_Management/LAUNCH/WV6_WV7_ACCEPTANCE_CONTRACTS.json` preserves the
established meanings: WV-6 is the native-Windows Core Ring Tier 1 + Minimum
Shelf/MCP proof, and WV-7 is the winget/Scoop dry-run + devcontainer/Docker +
installer happy-path distribution proof. Run
`python3 -I scripts/test_garnet_wv_acceptance_status.py` after changing either
contract or reporter. The two `--gate` commands are expected to exit nonzero
with `state=pending` until their exact-candidate, hash-verified Windows evidence
manifests exist; never turn absence into acceptance or perform a Jon-only
action from the reporter.

Post-acceptance U-35 drift does not redefine the product digest. The WV-6 and
Minimum Shelf reporters retain the pair at the exact frozen head only when
that head's tree and pair match the recorded boundary and every changed path
through the candidate tip is in the separately enumerated record class. That
class includes the established evidence/review surfaces and
`ops/wv6-reaccept/**`; any other changed path is RED and is named. Keep this
tolerance separate from `FROZEN_MUTABLE_PREFIXES`, which remains the exact
four-prefix digest definition.

Acceptance is the last content operation on a candidate. Any later merge that
changes a non-record byte supersedes the existing acceptance with preservation;
it never widens the record class or bends the verifier. Freeze the final merged
tree, perform native acceptance, and rebind its pins in one terminal ceremony.
Later reviewer records may ride above that boundary only through the proven
U-35 record-class tolerance. This is U-57, demonstrated by
`ops/gate-topology/evidence/11-third-merge-integration-red.txt`.

The reporter reads evidence ONLY through a descriptor bound to the evidence
directory (`O_DIRECTORY|O_NOFOLLOW`), binds every intermediate component of an
artifact path the same way before touching the leaf, and reads each file once
through the descriptor it checked. A platform without `dir_fd` support has no
pathname fallback: the reporter states that acceptance is not available there
and never accepts — acceptance runs on POSIX hosts over the committed Windows
evidence. The byte rule for JSON evidence is strict UTF-8, no byte-order mark,
LF-only; artifacts stay byte-opaque. Nothing is swallowed: an entry the
inventory cannot inspect, a directory it cannot open, a descriptor it cannot
inspect, and any symlink/FIFO/socket beside the evidence are named findings
that keep the gate `partial`. The post-read identity (device, inode, size,
mtime, ctime) is a change detector, not proof of byte immutability — an
unprivileged same-inode writer (a shared writable `mmap` through a hard link)
sits outside it. A parent directory renamed or replaced *after* the reporter
bound it is survived, not reported: the read continues in the bound directory
and the replacement is never read for that file. Every descriptor release is
named on failure and never retried. Any change
to these invariants needs a red test in
`scripts/test_garnet_wv_acceptance_status.py` first, and the cross-family
review of the change must be able to reproduce the defect against the base.

## Lane 0 Frozen Backlog

`ops/lane0/frozen-backlog.json` is the machine authority for the Lane 0
claim-state freeze. Only `implemented`, `partial`, `planned`, and `research`
are valid states. Implemented clauses must name tracked current code and
tracked executable evidence; partial entries must preserve both the implemented
and open clauses. A future destination is always labeled `future-not-evidence`
and cannot promote a claim.

Run `python3 -I scripts/test_garnet_frozen_backlog_status.py` and
`python3 -I scripts/garnet_frozen_backlog_status.py --gate` after changing the
backlog, its human rendering, or any evidence path it cites. Lane 2C remains
partial until a deterministic reporter verifies three exact-candidate stress
cases exceeding four minutes; ignored fixtures and the historical 0.03-second
run do not satisfy that contract.

## Lane 0 Closeout Gate

`python3 -I scripts/garnet_lane0_closeout_status.py --gate` is the final
repository-local authority for the Lane 0 reconciliation archive. It requires
exact, sorted SHA-256 coverage of `ops/lane0/evidence/`, verifies the
ARCHIPELAGO ledger with the upstream JSON hash algorithm and zero-hash genesis,
derives all four denominators from the captured reporter payloads on every
run, and requires the exact command inventory, gate bindings, chronology, and
an independently approved final integrated review with zero open Critical or
Important findings. Because Garnet squash-merges PRs, the durable review marker
separates the exact pre-squash `reviewed_head` from landed-content proof:
`merged_commit` must exist on the authoritative upstream main first-parent
history and its tree must equal `reviewed_tree`. A reviewed-tree mismatch, a
missing merged commit, an unavailable authoritative main ref, or a merged
commit absent from that first-parent history is RED. Never require the
pre-squash reviewed head to be an ancestor of main, and never use the content
digest to backdate independent review over later commits. Content-proof Git
reads ignore `refs/replace`, and each lane must pin its exact reviewed and
landed boundary facts outside the two mutable state copies. It rejects
symlinks, path traversal, duplicate entries, extra files, missing files, stale
hashes, semantically contradictory reseals, a fifth readiness denominator, or
any launch state other than HOLD. The gate reads no fork branch, ambient
credential, or environment variable.

Run `python3 -I scripts/test_garnet_lane0_closeout_status.py` after changing the
Lane 0 audit, evidence manifest, ledger, closeout state, or four-denominator
record. The S6 verdict remains `advisory` at band 3/5 until the pending browser
runtime journey and current Lane 2C duration proof exist; an empty waiver list
does not turn advisory evidence into enforced governance.

Every `ops/**/evidence/**` path is byte-exact under `.gitattributes` (`-text`).
Do not normalize or silently reseal evidence to repair a platform checkout;
the worktree bytes must equal the committed blob bytes on Windows and Unix.
The archived Lane 0 PR-body candidate remains review provenance only. Its
changed-path check is reconstructed from the main-reachable
`base..merged_commit` range plus the exact disclosed post-review companion;
never require the discarded pre-squash candidate object or a `refs/pull/*`
fetch to make the closeout gate pass.

## Repository Text Byte Policy

`python3 -I scripts/garnet_text_byte_policy_status.py --gate` enumerates
CR-bearing text blobs at the exact current commit and tree. It is path-based:
never replace its violating-path output with a pinned repository-wide count.
Captured bytes under `proofs/**` and `ops/**/evidence/**` are excluded from
this text policy and remain governed by their byte-exact manifests and the
evidence-integrity gate.

Run `python3 -I scripts/test_garnet_text_byte_policy_status.py` after changing
the checker, its exclusions, or line-ending attributes. Generated Mission
Control HTML must be regenerated by its owning `render-sotu.mjs`, never
hand-edited; the renderer must reject CR-bearing inputs and output.

## Research Corpus and Competitive Watch

`research/README.md` is the canonical A–F corpus map. Legacy paths stay live
until a dedicated link-checked migration; do not move engineering crates or
import absent external corpus files during documentation cleanup. The former
June reassessment path is an explicit compatibility pointer to the canonical
`research/2026-06/` copy.

`research/QUARTERLY_COMPETITIVE_WATCH.md` owns the standing cadence and report
contract. Run
`python3 -I scripts/test_garnet_quarterly_competitive_watch_status.py` and
`python3 -I scripts/garnet_quarterly_competitive_watch_status.py --gate` after
changing it. The contract being active is not a completed watch report. Search
misses are coverage statements, never evidence that a competitor or standard
does not exist.

## Release Matrix and Installers

`.github/workflows/linux-packages.yml` builds the release matrix on every run:
Linux x86_64 and ARM64 `.deb`, `.rpm` and tarball, macOS Apple Silicon and
Intel tarballs, and the Windows x86_64 zip. The tag-only `release` job
requires all nine assets by name and composes one `SHA256SUMS` over them; a
missing platform fails the release. It signs that manifest when
`GPG_SIGNING_KEY` is set; without the key a tagged release fails closed unless
the repository variable `ALLOW_UNSIGNED_RELEASE` is `true`. The asset names are a contract shared
with `docs/install.sh` (`asset_name`) and `docs/install.ps1`: change them
together.

The required producer jobs (`build-packages`, `smoke-deb`, `smoke-rpm`,
`shellcheck-installer`, `macos-cli-tarballs`) carry pinned semantic
fingerprints in `.github/rulesets/required-context-producers.json`, covering
the workflow's global policy, the job definition and its transitive `needs`.
Add release work as new optional jobs; editing a required job is a governance
change to that inventory. `scripts/test_garnet_workflow_schema_policy.py`
pins the projected context count.

Installers verify before they install. Both check the downloaded asset
against the release's `SHA256SUMS` before extracting it. `install.ps1`
follows redirects itself and refuses any hop that is not https, accepts
`file:///` only for local paths, and reads only the root `garnet.exe` entry
into one fixed path. `install.sh` restricts curl with `--proto '=https'`,
stops on Windows before any download, and must stay byte-identical to
`installer/sh.garnet-lang.org/install.sh`. Integrity is not authenticity:
that comes from `SHA256SUMS.asc` (`docs/release-signing.md`).

## Required Contract Index

Every path below is part of the current contract surface and must remain present unless the owning scope is removed or renamed.

- `/AGENTS.md`
- `/docs/AGENTS.md`
- `/C_Language_Specification/AGENTS.md`
- `/F_Project_Management/AGENTS.md`
- `/garnet-parser-v0.3/AGENTS.md`
- `/garnet-parser-v0.3/fuzz/AGENTS.md`
- `/garnet-interp-v0.3/AGENTS.md`
- `/garnet-check-v0.3/AGENTS.md`
- `/garnet-memory-v0.3/AGENTS.md`
- `/garnet-actor-runtime/AGENTS.md`
- `/garnet-stdlib/AGENTS.md`
- `/garnet-cli/AGENTS.md`
- `/garnet-cli/templates/AGENTS.md`
- `/garnet-convert/AGENTS.md`
- `/garnet-cst/AGENTS.md`
- `/garnet-prim-macros/AGENTS.md`
- `/garnet-lsp/AGENTS.md`
- `/garnet-vm/AGENTS.md`
- `/garnet-wasm/AGENTS.md`
- `/garnet-registry-stub/AGENTS.md`
- `/apps/garnet-studio/src-tauri/AGENTS.md`
- `/apps/garnet-studio-macos/AGENTS.md`
- `/examples/AGENTS.md`
- `/xtask/AGENTS.md`

Run `python3 scripts/check-agent-contracts.py` after changing this index or any `AGENTS.md` file.

## Change Rules

Before editing a subsystem, read the closest owning `AGENTS.md` plus this root file.

When a code change alters behavior, ownership, invariants, public commands, template shape, or required tests, update the closest owning `AGENTS.md` in the same change. Update parent docs too when the higher-level architecture or boundary changes.

Do not let handoff files become the only source of current truth. If a handoff records a durable rule, promote that rule into the relevant spec or `AGENTS.md` file.

Do not add hidden compatibility seams, generated artifacts, or ad hoc scratch directories as tracked content unless the owning contract says they are durable project state.

## Rolling Trust Record Succession

Structured `F_Project_Management/W_TRUST/*.review.json` records are append-only.
When a candidate range contains more than one record, their introduction
commits and `reviewed_head` values must form the same strict linear ancestry.
Only the uniquely tip-most record binds the full-range `touched_paths`, content
digest, and authenticated GitHub review transport. Earlier records remain
preserved provenance: modification, deletion, forked succession, duplicate
heads, or a later record that backdates `reviewed_head` is RED.

Run `python3 -I scripts/test_garnet_trust_kernel_review_status.py` after changing
record discovery, succession selection, content binding, or review transport.

## Rolling Review Venue, Readback, and Canonical Bytes

U-66 remains the default venue law: one CI firing per exact readback head, and a
close/reopen or rerun is not an idempotent refresh. U-59 is its only exception.
It permits one same-run, same-head **Re-run all jobs** only after attempt 1 emits
the canonical `approval_pending_only/[approval-absent]` eligibility receipt and
the designated reviewer approves the exact unchanged record-containing head.
The carrier is a distinct authenticated Actions-write identity and transports
only the rerun; it gains no review authority. No partial, job-only, debug,
dispatch, close/reopen, new-run, or third-attempt path is equivalent. Until the
carrier exists and `r2_role_separation_v1` is executable and green, the
exception is contract law but is ineligible for activation.

Interim practice, disclosed rather than enforced: since 2026-09-13 the
maintainer has accepted approve-then-re-run, in which `IDC-Trust-Review`
approves the exact record-containing head and then triggers one re-run
(#585, #589, #591, #592, #593). The approving account is also the carrier, so
this does not satisfy `r2_role_separation_v1`, and no gate checks it. The
#585, #589, #591 and #593 records state it under their venue limits; the two
#592 records do not. It stays in force until S-R1
supersedes U-59, and it is never described as enforced.

Attempt 2 treats the replayed event payload as stale coordinates, never current
authority. It uses fresh bounded transport for the PR, base, commits, reviews,
selected review, attempt-1 artifact, workflow-run object, both attempt-specific
jobs endpoints, governance, bypass, and required contexts. The all-jobs proof
compares the fully expanded predecessor-owned job multiset and requires a new
positive job ID for every row, including jobs that passed on attempt 1.

The final premerge readback is dual. The reporter emits the authenticated
PR/head/tree/base/record/latest-review and governance projection; Jon reads that
emission immediately before the merge click. These are detection acts, never
prevention or an atomic merge lock. Any delay or visible UI-state movement
requires a fresh reporter emission and a fresh Jon readback. This procedure
does not delegate Jon's merge authority to the reporter, reviewer, or carrier.

U-74 is the rebase-propagation doctrine. CI evaluates the advertised PR head,
not a synthetic merge ref. A cure that lands on main reaches an existing PR
only after that branch rebases onto the new base and emits a fresh event; when a
sibling merges under the strict up-to-date policy, the other siblings become
`BEHIND`. A rerun cannot propagate new base bytes. The U-59 exception may
re-observe one unchanged eligible head, but it cannot substitute for a U-74
rebase.

Canonical structured records use the byte contract implemented at
`scripts/garnet_trust_kernel_review_status.py:921`:

```python
(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()
```

That means UTF-8, literal non-ASCII characters, lexicographically sorted object
keys, two-space indentation, LF line endings, and exactly one trailing LF. The
reporter compares the supplied bytes to this serialization; duplicate keys,
unknown keys, aliases, alternate escaping, reordered keys, CRLF, missing final
LF, or extra trailing bytes are RED.

Run `python3 -I scripts/test_garnet_trust_kernel_review_status.py` and the agent
contract checks after changing this venue, readback, propagation, or canonical-
record procedure.

## Phase ID Allocation

Phase identifiers (e.g. `Phase 6BT`) are a single shared global counter. With
multiple concurrent agents, hand-picking a letter causes collisions (PR #74 and
PR #75 both shipped as "Phase 4BI"). Before choosing a phase id:

1. Run `python3 scripts/garnet_phase_id.py` and use the id it prints.
2. Never hand-pick or reuse a letter from memory or a stale handoff.
3. CI and agents may run `python3 scripts/garnet_phase_id.py --check <ID>`;
   it exits non-zero if `<ID>` already appears in the implementation plan,
   the phase ownership register, or recent git history.

This rule is procedural memory: it changes agent behavior, so it lives here,
not only in a transcript.

## Verification Ladder

For documentation-contract changes, run:

1. `python3 scripts/check-agent-contracts.py`
2. `python3 scripts/test_check_agent_contracts.py`
3. `cargo fmt --all -- --check`
4. `cargo test -p garnet-cli new_cmd`
5. `cargo test --workspace --no-fail-fast` when Rust behavior changed.

For release-impacting work, follow the latest verification ladder in `F_Project_Management/`.

## Playground Phase 1 Contract

`docs/playground/live.js` presents committed WASM results without granting host
authority. Raw adapter JSON remains available beside readable results. The lane
card is an illustration, never merge approval: independently check both inputs,
block parser/checker failures, require human review for aggregate or per-function declared gains, and
keep unchanged declarations neutral because complete checker coverage is unknown.
The declaration table contains annotated functions only; omissions never mean
no authority. Editing either source invalidates displayed decisions.

Share links use a versioned UTF-8 fragment capped at 16,000 encoded characters.
Restore text without execution or HTML interpretation; reject invalid schemas,
UTF-8 and oversized input. The fragment is not encryption or a secret store.
The evidence badge reports recorded package/source digests, never an invented
build commit. Keep the plain editors keyboard escapable with Escape then Tab; Tab on a
selection must preserve its text. Restore hash changes without execution and
invalidate prior results. Catch adapter failures and distinguish them from
clean authority denials. The landing page discloses service-worker precaching.

When changing the playground, update `scripts/smoke_garnet_playground_phase1_journeys.mjs`
and run `node scripts/smoke_garnet_playground_browser.mjs` after committing all
runtime inputs. Its proof includes readable/raw results, lane failure states,
declarations, shared input, presets, keyboard controls, provenance, 375px and
iframe behavior, and first-online-install then offline run/check/diff. Include
all browser dependencies in the versioned service-worker precache and preserve
other applications' caches. Browser proof and readiness gates bind these bytes;
UI success alone does not certify language completeness or merge policy.

The landing page `docs/index.html` and `docs/service-worker.js` are among those
runtime inputs (`BROWSER_RUNTIME_INPUTS` in `scripts/garnet_wasm_readiness.py`).
A copy edit to either one fails the required `garnet_wasm_readiness.py --gate`
until the proof is re-recorded, so the same PR must commit the edit, re-run
`node scripts/smoke_garnet_playground_browser.mjs`, and commit the refreshed
`F_Project_Management/LAUNCH/W_PLAY_BROWSER_PROOF.json` and its screenshot. That
re-record is not a WASM package rebuild. Do not remove either file from the
runtime inputs; the proof would go stale against the page it tests.

## Public website contract

Read `docs/AGENTS.md` before changing the website. It owns the shared header,
concise front door and complete original homepage, truthful demonstrations,
installation controls, and playground themes. Candidate-bound browser proof
rules remain in force; local design QA does not transfer prior approvals.

## Idiomatic Corpus Contract

`scripts/garnet_idiomatic_corpus.py` verifies the curated idiomatic examples
under `examples/idiomatic/` (`typed_errors.garnet`, `state_machine.garnet`,
`defer_cleanup.garnet`, `unless_until_guard.garnet`). Each entry must pass
`garnet check` with exit `0` and a word-bounded `0 diagnostics` marker, pass
both `garnet run` (`--interp`) and `garnet run --vm` with exit `0`, match its
expected trimmed lines in the combined stdout/stderr output in strict
sequential order, reject any configured forbidden output substrings, and
preserve newline-normalized combined output parity between `--interp` and
`--vm`. Subprocess runs close stdin (`/dev/null`) and fail closed on a
30-second timeout.

In `scripts/test_garnet_idiomatic_corpus.py`, live corpus tests skip only when
no local `target/{release,debug}/garnet` build exists and `GARNET_CLI` is unset
or empty. A nonempty `GARNET_CLI` override that does not point to an existing
file must fail closed rather than skip. Do not require `CORPUS` to match every
`examples/idiomatic/*.garnet` file in CI so external Fast-Lane PRs can add
examples before a trust-kernel follow-up wires them into the harness. Run
`python3 -I scripts/test_garnet_idiomatic_corpus.py` (with and without
`GARNET_CLI`), `python3 -I scripts/garnet_idiomatic_corpus.py --format md`, and
`python3 scripts/check-agent-contracts.py` after changing either script.
