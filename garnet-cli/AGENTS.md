# AGENTS.md — CLI Contract

## Scope

Owns the `garnet` binary, subcommand routing, template embedding, deterministic manifests, project scaffolding, formatting/docs commands, parse-mode routing, and user-facing command text.

## Stable Contracts

- CLI output must be truthful about release readiness and installer availability.
- Templates are embedded with `include_str!`; adding a template file requires adding it to `new_cmd.rs` or it will not ship.
- Public commands should fail clearly with actionable errors.
- `garnet check` is allowed to fail safe / `@bounded` programs with
  `check.bounded_loop` when loop bounds are not statically derivable. The
  message must preserve the static-only boundary and must not imply Wasmtime
  fuel or runtime loop enforcement.
- `garnet parse` defaults to AST mode. `garnet parse --mode cst <file>` routes
  to the canonical rowan `garnet-cst` parser and must report round-trip truth
  and recorded CST errors explicitly.
- `garnet repl` (RB-7) hosts the `reedline` line editor and the REPL ergonomics
  (`?doc`, `:caps`, completion, multiline). **`reedline` stays a `garnet-cli`
  dependency ONLY** — never add a terminal line editor to `garnet-interp`, which
  must keep compiling to `wasm32-wasip1` (RB-6). The command dispatch is a pure,
  unit-tested core with a non-TTY plain fallback; keep it that way so behaviour
  is testable without a terminal. `:caps` reports a **declared/available**
  authority surface and must stay labeled NOT an enforced budget — `@caps` is
  enforced per-function at entry (S90), and a bare prompt call holds no
  capability frame; never let `:caps` imply a live runtime grant.
- `garnet run` must load user source under the selected program entry's
  `@caps` frame before evaluating top-level `let`/`const` initializers. A
  load-time host call in an initializer is still authority-bearing runtime
  behavior and must not run outside the entry capability gate on either backend.
- Dependency preload (`garnet run --interp`) is FAIL-CLOSED for the complete
  setup boundary (S114 acceptance, cond. #5; Lane 1 fail-soft repair): an
  unreadable or malformed dependency table, missing/non-directory/unwalkable
  declared vendor path, unreadable/non-regular vendored source, source
  parse/load failure, or authority trap aborts before user `main` and returns
  non-zero. None of these conditions may warn/skip and continue green. A bare
  file with no project manifest and a project with an empty dependency table
  remain valid controls. `Garnet.toml` is parsed as TOML 1.0, including quoted
  or spaced headers, dotted keys, inline top-level tables, and dependency
  subtables; each semantic dependency must contain exactly the path+vendor or
  registry+version+vendor string keys. Malformed or duplicate keys are RED.
  Each dependency named `<name>` is bound only to
  `.garnet/vendor/<name>`. Mismatched, dot, parent/traversing, absolute,
  symlinked, or otherwise escaping vendor paths are setup failures. Vendored
  source bytes are read from an identity-checked retained file handle and are
  never reopened after validation.
- `garnet test` discovery and helper setup are likewise FAIL-CLOSED. An existing
  project root must first resolve to a readable directory (an explicit missing
  path is not an empty project). An existing `tests` path that is not a readable
  directory, any per-entry enumeration or metadata failure, and any existing
  `src/main.garnet` that is unreadable or non-regular returns non-zero; helper
  parse/load failure fails the affected tests. Only an absent input under a
  validated project root (or the explicit `--no-main` opt-out) is omission, and
  setup failure must never become a green no-files or partial-context run.
  At most one positional project root is accepted; a second is a usage error.
  Discovered test and helper sources use the same identity-bound retained-handle
  read as vendored sources, so a path swap cannot change later-loaded bytes.
- `garnet agent-loop` is a four-stage gate: `check` -> `diff-caps` -> `run` ->
  `seal`. A proposal that fails `garnet check` is rejected before runtime or
  sealing, and the seal-out path must remain absent on that rejection path.
  A caller-supplied `tool=` replaces the default tool label. Empty or duplicate
  attestation keys, including collisions with reserved loop metadata, fail
  during argument parsing before any proposal runs.
  Per-function capability gains and new functions are printed on stdout and,
  with `--record-dir`, also written to `diff_caps.txt`; stdout does not name
  the file. Every `--record-dir` artifact is checked: one that cannot be
  written is named on stderr and the loop exits 2. `decision.md` is written
  last: every mention of an artifact that could not be written is marked
  "(not written)", and the missing ones are listed.
- **ADR 0016 (Models stay out of the trust path — D-42):** `garnet-suggest-llm`
  is removed from the workspace, and
  `garnet-cli/tests/adr_0016_no_model_or_http_closure.rs` proves (with full
  `(name, version, source)` lockfile identity, explicit denylist, and a
  fail-closed reviewed closure allowlist) that no crate in `garnet-cli`'s
  transitive `Cargo.lock` dependency closure links an HTTP client, an ML
  runtime, `garnet-suggest-llm`, or an unclassified crate.
- **ADR 0017 (No track record lightens review):** `garnet-cli/src/strategies.rs`
  only synthesizes scrutiny-adding `warn_repeated_<error_kind>` heuristics and
  never synthesizes `skip_check_if_unchanged_since_last_ok`. `garnet-cli/src/provenance.rs`
  explicitly quarantines any legacy persisted `skip_check_if_unchanged_since_last_ok`
  row even if validly HMAC-signed. `garnet-cli/tests/adr_0017_cache_invariance.rs`
  guards this invariant across `check`, `diff-caps`, and `agent-loop`.
- `garnet convert` writes `<stem>.<lang>.garnet` and its three sidecars. It
  refuses an existing output path that is not a regular file, and any output
  that is the same file as the source or another output (compared by file
  identity with `same-file`, so hard links and other spellings count on every
  platform). Its "output parses: yes" line is backed by reading the written
  `.garnet` back, comparing it with what was emitted, and parsing those bytes.
- `garnet diff-caps` human text output and exit codes (0 = no expansion,
  1 = authority expanded, 2 = usage/parse error) are load-bearing for CI
  scripts and integration tests — byte-stable, never reworded casually.
  `--machine` (RB-1, Directive 15) is purely additive: a deterministic
  single-line JSON verdict (`garnet.diff-caps.machine/1`) with identical
  exit codes, scoped to the declared surface only (no bounds-delta claim;
  bound annotations are not part of the caps surface). On exit 2
  (usage/parse error) no JSON is emitted — stdout empty, error on stderr.
- The opt-in `diff-caps --machine --review` has its own
  `garnet.diff-caps.review/1` contract. Never route existing gates through
  it implicitly. It compares qualified syntactic labels per relative file,
  retaining functions without annotations. `file_changes` reports additions
  and removals even for empty sources, separately from `changes` for functions.
  Added or removed files or functions,
  gains and annotation churn request human review (1). A stable declaration
  surface or a pure narrowing returns 0. Neither authorizes code. Invalid
  input, duplicate labels, repeated caps annotations, skipped directories
  or linked source files return 2 with no JSON. This also applies to
  unsupported impl identities and owner collisions. Old and new source digests
  identify parsed bytes. Confirm authorship separately. Run the diff_caps_review tests
  alongside diff_caps and man_page before changing this surface.
- For file additions and removals, pass `--added FILE` or `--removed FILE`
  after `diff-caps --machine --review`. A missing side has a null digest.
  `check --format trace FILE` reports static diagnostics without running code.
  Ranges use zero-based UTF-16. Function precision anchors a definition.
  Each hop has a separate `call_range`. Missing ranges stay null, including
  fragment-local call sites. `method_by_name` indicates an approximation.
  A missing permission remains a diagnostic even when its path is incomplete.
  Stop at the first ambiguous target and omit the path for an ambiguous owner.
  Keep name-only method uncertainty even in omitted hops. For several method
  candidates or a last-segment fallback, show only the preceding path and
  `unresolved_call_range` (nullable). Never select an implementation.
  Keep the over-catch and bounded-loop ordinal joins in sync with
  `garnet-check` and rerun `review_flags` and `check_trace` after edits.
- `caps --review-profile PATH` emits `garnet.declarations/1` from the same
  complete scan. It retains the draft scope, producer and limitations.
  Never use a review record to grant runtime permissions. Keep
  `caps --standard-profile` and existing gate outputs byte-stable.
- The shared collector (`cmd::verify_gate::collect_targets`) must not hide
  DECLARED authority behind a directory name (crown C B-1). Skips are matched
  by NAME — a convention, not a verified ownership fact: `target`, `.git`,
  `.garnet-cache` at any depth, plus the ROOT-RELATIVE `<root>/.garnet/vendor`
  — the one path a dependency may bind to. An arbitrary `vendor/` or
  `node_modules/` at any depth is ordinary source and IS walked. A directory
  symlink met below the supplied root is not followed (a link loop must
  terminate) and is tallied under `symlinked-directory`; a linked `.garnet`
  FILE is read through the link; a link the walk cannot resolve (permission
  denied, a loop) is an error with no verdict, never a zero; the supplied root
  itself is resolved by the OS and walked. Every skip and every declined link
  is disclosed: `--machine` carries
  `skipped_path_count` + `skipped_paths` (rule names and counts only, never
  paths), additive within `garnet.diff-caps.machine/1`, and the human mode
  prints one `walk not total` line when the count is non-zero (byte-stable
  when it is zero). `skipped_path_count: 0` asserts that every directory the
  walk reached was read or tallied; ABSENCE of the field means a pre-cure
  binary and an UNKNOWN walk. `caps`, `verify` and `sandbox-policy` inherit the
  walk but do not yet surface the tally.
- `garnet seal` runs the edition-aware checker before emitting or writing any
  output; fatal findings reject, advisory diagnostics go to stderr and remain
  nonfatal. The current `seal/v2` subject is the BLAKE3 of LF-normalized source
  (`garnet-source-lf-blake3-v1`), binding declared capabilities and every other
  source edit. `ast_hash` stays a compatibility field, not the seal identity.
  `garnet verify <source> <seal.json>` rechecks source and independently
  regenerates the current seal, including provenance-chain bindings. Only
  exact producer JSON bytes with at most one final LF are accepted; duplicate
  or unknown fields, unsupported versions, and tampering fail. This verifies
  content binding, not signatures or independent authorship. `--signature`
  remains exclusive to the legacy deterministic-manifest format; that format
  keeps its existing signature checks. Seal bytes do not depend on whether
  cosign is installed: `tooling.cosign` is the fixed `seal::COSIGN_NOTE` and
  every predicate carries `"signed": false` (T5a, C2-07).
- Minimum Shelf's flagship seal is seal/v2 (resealed in T5a; Jon's ruling,
  2026-09-24). `minimum_shelf.rs` accepts only the statement it regenerates,
  taking just `parser_version` and `interp_version` from the committed seal so
  a CLI version bump alone does not refuse the package. `TRUSTED_SEAL_BLAKE3`,
  `TRUSTED_MANIFEST_BLAKE3`, `SHELF_PACKAGE.json` `sealBlake3` and the pins in
  `scripts/smoke_garnet_minimum_shelf.py` move together, and only with a
  recorded reseal such as `ops/lane2b/evidence/22-t5a-v2-reseal.txt`. Never
  generalize the shelf's version tolerance to arbitrary seals, and never
  rewrite earlier archived evidence files.
- `verify --caps-baseline` is an enforced acceptance condition on both verify
  routes: program-wide declared surface widening (S37) returns nonzero, and unreadable, malformed, checker-invalid,
  source-free directories, or partially walked input cannot become PASS or
  pending. Empty source files remain valid checker inputs. Supply
  explicit source roots when `.git`, `target`, vendor, or linked directories
  would be omitted. No-baseline runs keep their existing pending signal;
  external reviewer bands remain advisory. Baseline checking is a local
  filesystem observation, not an atomic snapshot of concurrently edited files.
  Test these contracts with `cargo test -p garnet-cli --test checked_seal_acceptance`
  and the Minimum Shelf suites after changing sealing or verification.
- Deterministic build/verify behavior must stay reproducible.
- Crash surface (RB-2): `src/lib.rs` AND `src/bin/garnet.rs` carry
  `#![deny(clippy::unwrap_used, clippy::expect_used)]` (tests exempt via
  `cfg_attr`). Sanctioned escapes: in-line `// INVARIANT:` allows, plus the
  ONE `// FAIL-CLOSED:` abort (`machine_key.rs` — cache integrity must not
  fail open; not an invariant, a documented contract). The
  malformed-corpus smoke (`tests/malformed_corpus_smoke.rs` +
  `tests/fixtures/malformed/`) asserts controlled 0/1/2 exits over check +
  both backends; keep it green and terminating (no unbounded recursion in
  the corpus — that is the S99 opt-in-ceiling boundary).
- Panic containment: `garnet eval`, `garnet repl`, `garnet test`, and
  `garnet doctest` invoke the interpreter on the main thread behind the
  unwinding panic firewall (`src/panic_firewall.rs`) — an interpreter panic
  becomes a controlled diagnostic exit, never a raw process abort or a
  killed REPL session. The `run` lane instead uses spawn-and-join on a
  large-stack thread. Stack overflow and other aborting faults are outside
  `catch_unwind` and require structural guards (e.g. the cyclic-value
  render guard); do not claim the firewall contains them. A new
  interpreter-invoking lane must route through the firewall or a
  structural guard (`tests/panic_firewall_lanes.rs` proves the lanes).
- `garnet_cli::mcp_schema` is the released MCP `2025-11-25` initialize-schema
  boundary. It validates known client capability and implementation metadata
  shapes while allowing only top-level vendor capability extensions. It is not
  a session, transport, tool router, or host.
- `garnet_cli::mcp` is the transport-free lifecycle/session boundary. It enforces
  initialize-first state, mandatory ping, initialized readiness, bounded exact
  request IDs, and explicit respond/no-response/close actions. Its default
  session keeps empty capabilities and method-not-found responses; the explicit
  application callback lets a bounded host advertise and handle only its own
  methods after readiness. Do not put transport, interpreter execution, or
  authority logic in the lifecycle module.
- `garnet_cli::minimum_shelf` freezes Core Ring Tier 1 to exactly one
  Garnet-owned tool, `garnet.core.double`, with the exact input object
  `{ "value": <i64> }`. The implementation invokes Garnet in-process through
  the strict interpreter and panic firewall. Its MCP application host exposes
  only `tools/list` and `tools/call` after the released lifecycle is ready.
  Do not widen this module into a hosted registry, arbitrary source runner,
  network host, or Tier 2/3 surface; package sealing and raw-byte framing remain
  separate fail-closed boundaries.
- `garnet mcp-serve --package <dir>` is the only production constructor for
  the Minimum Shelf host. It accepts only the exact repo-bundled flagship:
  package manifest, source, and unsigned in-toto predicate bytes are BLAKE3
  pinned; source AST/build/capability bindings are re-derived; paths must be
  regular non-symlink files. A locally edited or freshly resealed lookalike is
  rejected before the host or interpreter tool is constructed. The unsigned
  predicate is content provenance, not an external identity signature.
- `garnet_cli::mcp_stdio` is the bounded byte framer for Minimum Shelf. It
  accepts exactly one canonical `Content-Length: N\r\n\r\n` header, caps header
  and body sizes, rejects text-mode LF framing, and emits framed JSON-RPC parse
  errors. Never route it through line or text readers. The real process entry
  must put Windows stdin/stdout in binary mode before serving.
- New agent-documentation tooling should start as opt-in or checking behavior before becoming a language requirement.

## Required Checks

```sh
cargo test -p garnet-cli
cargo test -p garnet-cli --test mcp_initialize_schema
cargo test -p garnet-cli --test mcp_protocol_adversarial
cargo run -p garnet-cli -- --help
```

For template changes, create each template and run `garnet test` inside it when possible.

## Child Contracts

- `/garnet-cli/templates/AGENTS.md` owns scaffolded project-template expectations.
