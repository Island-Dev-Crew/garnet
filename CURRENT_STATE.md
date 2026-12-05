# Garnet Current State and Reviewer Guide

Date: 2026-07-14
Status: research-grade language/toolchain prototype

This is the first file a fresh MIT reviewer, contributor, or agent should read
after `README.md`. It separates current executable truth from historical proof,
research corpus material, generated artifacts, and local scratch.

> **Latest release: `v0.8.5` (2026-12-05, tag → `c0824937`).** Checksum-verified binaries
> for Linux x86_64/ARM64 (glibc 2.34+), macOS and Windows, plus Ruby/Go syntax
> upgrades (`do/end`, `unless`/`until`, lexical `defer` with `BE-F1` trap preservation),
> ADR-0016 D-42 zero-LLM closure, and the zero-dependency `actions/diff-caps` GitHub
> Action; see `CHANGELOG.md` `[0.8.5]`. The v0.8.1 summary below remains accurate for
> that release.
>
> **v0.8.1 milestone truth (re-cut 2026-06-07).** `v0.8.1`
> (annotated → commit `8107c01`) was a research-grade milestone covering the
> S91–S120 trust-kernel / capability-bounded-acceptance runway (enforced
> `@caps` + `@max_depth` on both interpreter and VM backends; cross-OS
> trap-parity; the `agent-loop` accept/reject + seal "ultrapunch"; Linux-only
> seccomp application; sealed provenance + transparency log; a HIGH red-team
> finding plus — under **independent, cross-lineage re-verification** (OpenAI
> Codex) — two further HIGHs (load-time `@caps` bypass + invalid-`@max_depth`
> seal), all fixed (`4994867`, #421/#424) with deny-by-default mediation closing
> the residual fail-open lanes, Opus-final-reviewed and `/code-review ultra`-gated:
> **independently-re-verified-with-fixes**; Jon's separate scoped governance
> acceptance is recorded as `accepted-scoped` (2026-07-12) — neither fact is
> an independence relabel or a self-attested closure). The `v0.8.1`
> Release shipped **`garnet-0.8.1-*` CLI binaries** (`.deb`/`.rpm`/darwin
> tarballs) + a CycloneDX SBOM + a GPG-signed `SHA256SUMS.asc` — the S91–S120
> work is now in the published binary (verify per `docs/release-signing.md`).
> Not production / 1.0. The narrative below still carries v0.5-era detail; for
> the v0.8.x record see `CHANGELOG.md`,
> `F_Project_Management/GARNET_POST_0_8_1_SYSTEM_HANDOFF.md`, and
> `F_Project_Management/AGENT_COORDINATION_LEDGER.md`.

## Current Truth

> **Truth Lock current-truth note (2026-07-11).** Four launch-critical
> procedural facts, each with its proving artifact:
> integer arithmetic is **checked by default** for `/`, `%`, `+`, `-`, `*`,
> and unary `-` on both backends per RFC-0002
> (`rfcs/0002-integer-overflow-policy.md`; proven by
> `garnet-interp-v0.3/tests/overflow_guards.rs` and
> `garnet-cli/tests/overflow_parity.rs` — explicit wrapping operations remain
> deferred); the `eval`/`repl`/`test`/`doctest` CLI lanes run behind the
> unwinding **panic firewall** (`garnet-cli/src/panic_firewall.rs`,
> `tests/panic_firewall_lanes.rs`) with aborting faults handled by structural
> guards (`tests/cyclic_value_render.rs`); the **native Linux lane L1–L4** is
> proof-recorded (`proofs/linux/`, consumed by readiness reporters per
> `F_Project_Management/GARNET_LINUX_LANE_COMPLETION_DOSSIER_2026_07_01.html`);
> and the canonical **launch-readiness ledger** is
> `F_Project_Management/LAUNCH/LAUNCH_READINESS.md`, rendered state from
> `scripts/garnet_launch_readiness_status.py` (machine authority for
> reporter-derived rows and the evidence-base validator only).

- **Repository root:** this directory, not the older `Garnet_Final/` bundle.
- **Active implementation:** Rust workspace crates at the repository root.
- **Current language status:** research-grade prototype, not a complete
  production language.
- **Canonical language spec:** `C_Language_Specification/GARNET_v1_0_Mini_Spec.md`.
- **Current implementation-vs-spec status:**
  `C_Language_Specification/GARNET_v0_4_2_Conformance_Matrix.md`.
- **Current runnable app evidence:** `examples/mvp_01_*.garnet` through
  `examples/mvp_11_*.garnet`; each must parse and check. Positive examples must
  run successfully; `examples/mvp_11_signed_hotreload_mismatch.garnet` is an
  intentional expected-failure fixture and must exit nonzero with
  `BLAKE3 fingerprint mismatch`.
- **Current first-user templates:** `garnet new --template cli`,
  `garnet new --template web-api`, and
  `garnet new --template agent-orchestrator`; each must test and run.

## What To Verify First

Use these commands from the repository root:

```sh
cargo fmt --all -- --check
cargo test -p garnet-cli --test examples
cargo test -p garnet-cli new_cmd
cargo test --workspace --no-fail-fast
cargo clippy --workspace --all-targets -- -D warnings
```

For the canonical app corpus:

```sh
for file in examples/mvp_*.garnet; do
  target/debug/garnet parse "$file"
  target/debug/garnet check "$file"
  if [[ "$file" == *"_mismatch.garnet" ]]; then
    if target/debug/garnet run "$file" 2>/tmp/garnet-mismatch.err; then
      echo "expected mismatch failure for $file" >&2
      exit 1
    fi
    grep -q "BLAKE3 fingerprint mismatch" /tmp/garnet-mismatch.err
  else
    target/debug/garnet run "$file"
  fi
done
```

For starter projects:

```sh
for template in cli web-api agent-orchestrator; do
  garnet new --template "$template" "/tmp/garnet-$template"
  (cd "/tmp/garnet-$template" && garnet test && garnet run src/main.garnet)
done
```

## Source Map

| Surface | Meaning | Current status |
|---|---|---|
| `garnet-parser-v0.3/` | active parser | current implementation; S22 allows selected keywords only as qualified path segments so official APIs such as `std::regex::match`, `std::process::spawn`, and `memory::working` parse without making those words legal bare identifiers. |
| `garnet-parser-v0.3/fuzz/` | S5 parser fuzz harness | source-present `cargo-fuzz` target for `parse_input`, seeded from canonical Garnet examples with strict parser budgets and scheduled nightly CI; local dogfood proves the harness runs for 60 seconds, but accumulated nightly fuzz hours and parser correctness proof remain unclaimed |
| `garnet-cst/` | canonical S15 rowan trivia-preserving CST | source-present rowan CST built cold via direct recursive-descent over the token stream; S15-Compare chose it as the canonical v0.7 CST. `parse_cst` round-trips byte-identically (canonical corpus + arbitrary-UTF-8 proptest), `cst_to_ast` has span-normalized structural parity with `parse_source` across the corpus, `parse_cst_vs_ast` bench ≈0.99× the AST path, and `tokens.rs` preserves #221's useful `TokenKind`+`Span` editor surface via `TokenInfo`/`identifier_spans`. The #221 in-parser CST was retired at RB-4a — the recorded precondition (rowan-backed LSP green) was met; `tests/token_view_parity.rs` carries the token-view invariant directly against the shared lexer. |
| `garnet-interp-v0.3/` | active tree-walk interpreter | current implementation; S21 adds **qualified-first `eval_path`** (backward-compatible) + qualified dispatch in `stdlib_bridge.rs` for `core::math`/`cmp`/`iter`/`std::base64`; S22 completes the remaining Layer-1 runtime surface (`std::json`/`regex`/`uuid`/`env`/`process`/`log`) and `memory::working|episodic|semantic|procedural` constructors returning live Mnemos handles; S23 adds `std::process::spawn_args` (explicit literal argv) and `std::process::output` (run-to-completion stdout/stderr/exit-code capture as a map); S24 adds `std::log::to_file` (`@caps(fs)` file sink appending formatted log lines); S26 dispatches the `core::result::{ok,err,map,and_then,or_else,unwrap_or}` combinators over `Result` Variants (higher-order via `call_value`); S27 dispatches `core::option::{some,none,map,and_then,unwrap_or}` over `Option` Variants; S28 completes `core::iter` with `zip`/`chain`/`collect` (Range→Array materialize), so all 9 `core::iter` combinators are runnable. |
| `garnet-vm/` | S2 bytecode VM scaffold | source-present VM scaffold for the MVP fixtures; 15 native opcode families, deterministic serializer, bounded Criterion harness, and function-level fallback to the tree-walk interpreter; not a production VM or stable bytecode ABI |
| `garnet-check-v0.3/` | safe-mode, CapCaps, and `@stability` validator | current implementation; S17 adds a registry-driven `@stability` advisory (`src/stability.rs`, **non-fatal**: experimental/deprecated → warning, frozen → info) and `@caps(env)` as a known capability. S29 adds **opt-in error-level enforcement**: with `GARNET_STABILITY_ERRORS=1` set, experimental/deprecated call sites become the FATAL `CheckError::StabilityError` (flips `CheckReport::ok()` → non-zero CLI exit); default stays warning-level. Source-level `@stability(...)` on user functions is pending a parser handoff to mac-opus. |
| `garnet-memory-v0.3/` | Mnemos reference memory stores | current implementation |
| `garnet-actor-runtime/` | threaded actor runtime crate | staging (ADR 0015); nothing in the workspace links it, so no `garnet` command reaches it. Programs run in-process actors in the interpreter |
| `garnet-stdlib/` | capability- + layer/stability-tagged primitives | S17 expands to **77 registry primitives** (40 Layer-0 `core::`, 37 Layer-1 `std::`), each tagged with a `Layer` + `Stability` tier; 100% carry an explicit `@stability` (24 existing → `stable`, 53 v0.7 additions → `experimental`). New Layer-0 combinators (`iter`/`result`/`option`/`cmp`/`math`) + Layer-1 modules (`json`/`regex`/`base64`/`env`/`process`/`uuid`/`log`) ship as real Rust host impls with unit tests; S21/S22 now dispatch the main v0.7 Layer-0/1 runtime surface from Garnet source. Layer model per `C_Language_Specification/GARNET_STDLIB_LAYER_POLICY.md`. |
| `C_Language_Specification/GARNET_STDLIB_LAYER_POLICY.md` | S17 stdlib layer policy (normative) | five-layer model, promotion/deprecation policy, the `@stability` semantics + enforcement table, and the "capability surface + spec volatility = layer assignment" principle; the spec S18 `@garnet-lang/*` packages code against |
| `scripts/garnet_stdlib_layer_gate.py` | S17 stdlib layer + `@stability` gate | reports primitives by layer + explicit-`@stability` coverage + deprecated/removal targets; enforces ≥ 50 primitives and ≥ 95% explicit `@stability`; feeds the `stdlib_layer_policy` readiness lane |
| `examples/novel_01..03_*.garnet` | S20 novel-composition programs | three runnable programs that **fuse** ≥ 3 Paper-VI contributions each (capability-budget + memory-recall + agent pipeline; BLAKE3 signed provenance + pipeline + determinism; release-gate + caps + provenance + memory quorum). `garnet check` clean + deterministic `garnet run` output. Modeled deterministically; live runtime integration tracked separately. |
| `scripts/smoke_garnet_novel_compositions.py` | S20-S22 novel-composition discovery harness | drives the CLI over the novel programs (`check` + exact `run` output) and reports the composition matrix; `test_garnet_novel_compositions.py` covers its pure logic. Now includes `novel_04` (S21 dispatched stdlib) and `novel_05` (S22 stdlib + Mnemos handles), 5/5 passing. Complements (does not duplicate) `smoke_garnet_studio_domain_matrix.py`. |
| `C_Language_Specification/GARNET_NOVEL_COMPOSITIONS.md` | S20 composition story (descriptive) | per-program: contributions fused, emergent capability, the novel discovery, and an explicit modeled-deterministically scope note; the agentic-coding story behind composing caps + provenance + memory + deterministic verdicts. |
| `examples/novel_04_dispatched_stdlib_pipeline.garnet` | S21 dispatched-stdlib proof | runnable program driving the now-dispatched `core::iter` (higher-order) + `core::math` + `core::cmp` + `std::base64` end-to-end via `garnet run`; deterministic. Tracked by `smoke_garnet_novel_compositions.py` (which also asserts the expected non-fatal `@stability` warnings). |
| `garnet-interp-v0.3/tests/mnemos_stdlib_combination.rs` | S21 Mnemos × stdlib smoke | Rust integration test composing the four Mnemos kinds (working/episodic/semantic/procedural) with the dispatched stdlib (BLAKE3 provenance + base64); proves the memory core composes with the stdlib at the system level. Feeds the `interp_stdlib_dispatch` lane. |
| `examples/novel_05_s22_stdlib_memory_pipeline.garnet` | S22 stdlib + Mnemos runtime proof | deterministic program driving `std::json`, `std::regex`, deterministic `std::uuid::new_v5`, `std::log`, and `memory::working`/`memory::episodic` handles through `garnet run`; tracked by `smoke_garnet_novel_compositions.py`. |
| `garnet-interp-v0.3/tests/stdlib_s22_dispatch.rs` | S22 source-level stdlib dispatch proof | Rust integration tests that load Garnet source using `std::json`, `std::regex::match`, `std::uuid`, `std::env`, `std::process`, `std::log`, and all four `memory::` constructors. Env/process are intentionally tested here, not in the deterministic novel example, because they touch host state. |
| `garnet-interp-v0.3/tests/stdlib_s23_dispatch.rs` | S23 source-level process dispatch proof | Rust integration tests that load `@caps(proc)` Garnet source calling `std::process::output` (asserts captured stdout + exit code) and `std::process::spawn_args` + `wait` (explicit argv, run-to-completion). Backs the `process_runtime_completion` lane; pairs with the `garnet-stdlib` `process` unit tests (which prove spaced-argv integrity on POSIX). |
| `garnet-interp-v0.3/tests/stdlib_s24_dispatch.rs` | S24 source-level log-file-sink proof | Rust integration tests that load `@caps(fs)` Garnet source calling `std::log::to_file` to append log lines, then `read_file` to read them back and assert ordered contents. Backs the `log_file_sink_runtime` lane; pairs with the `garnet-stdlib` `log` unit tests (append-not-truncate + IO error path). |
| `examples/novel_06_observability_provenance_pipeline.garnet` | S25 capstone (deterministic) | `@caps(fs)` program composing `std::json` + `std::log::to_file` (durable sink) + `memory::episodic` + `crypto::blake3` provenance; byte-stable output, tracked by `smoke_garnet_novel_compositions.py` (6/6). |
| `garnet-interp-v0.3/tests/host_effect_composition.rs` | S25 full-stack composition proof | `@caps(proc, fs)` Garnet program threading `std::process::output` (S23) → `std::log::to_file` (S24) → `memory::episodic` (S22) → `read_file` → `crypto::blake3`, asserting the composed token/recall/contents/exit-code/fingerprint (cfg-selected command + unique temp path). Backs the `host_effect_composition` lane. |
| `garnet-interp-v0.3/tests/core_result_dispatch.rs` | S26 core::result railway proof | source-level test running `core::result::{ok,err,map,and_then,or_else,unwrap_or}` with first-class function args (map over Ok, Err pass-through, and_then chain + short-circuit, or_else recovery, unwrap_or default → `[10,7,6,8,0,5,99]`). Backs the `core_result_dispatch` lane. |
| `garnet-interp-v0.3/tests/core_option_dispatch.rs` | S27 core::option proof | source-level test running `core::option::{some,none,map,and_then,unwrap_or}` (map over Some, None pass-through, and_then chain + short-circuit, unwrap_or default → `[10,7,6,8,5,99]`). Backs the `core_option_dispatch` lane. |
| `garnet-interp-v0.3/tests/core_iter_completion_dispatch.rs` | S28 core::iter completion proof | source-level test running `core::iter::{zip,collect,chain}` composed with the S21 `fold` (`collect(1..4)`+`collect([10,20])` chained → fold-sum 36; zip stops at the shorter → `[36,5,3,2,2]`). Backs the `core_iter_completion` lane. |
| `examples/novel_07_functional_core_pipeline.garnet` | S30 capstone (deterministic) | `@caps()` program composing `core::iter` (collect/map/fold/zip) + `core::result` (ok/map/and_then/unwrap_or) + `core::option` (some/map/unwrap_or) into a railway pipeline → `novel_07 final: 80`; tracked by `smoke_garnet_novel_compositions.py` (7/7). |
| `garnet-interp-v0.3/tests/functional_core_composition.rs` | S30 functional-core composition proof | integration test exercising both railway tracks: iter fold (20), Result Ok-railway (40) + Err-railway recovered via `or_else` (0), Option Some (80) + None default (7) → `[20,40,0,80,7]`. Backs the `functional_core_composition` lane. |
| `tools/garnet-lang-template/` | S18 Layer-2 package scaffold | local template for official `@garnet-lang/*` packages: README, dual-license files, CHANGELOG, `Garnet.toml` stability metadata, `garnet/lib.garnet`, and `tests/smoke.garnet`. This is scaffold source, not a published package. |
| `examples/garnet_lang_registry_seed/` | S18 local registry seed | filesystem-registry source proof for the first five Layer-2 packages (`http-client`, `llm`, `cli`, `test-property`, `log`) at v0.1.0. Each package declares Layer 2 / `experimental` metadata and runnable Garnet functions; source-level `@stability(...)` annotations remain pending the parser handoff. External `github.com/garnet-lang/*` repos are not yet created/published. |
| `examples/mvp_18_all_official_packages/` | S18 all-packages consumer smoke | local project that runs one primitive from each S18 package after `garnet add --registry` vendors the packages from the filesystem seed. Reproduced by `scripts/smoke_garnet_lang_packages_seed.py`; this is local source proof, not external registry publication. |
| `garnet-cli/` | user-facing CLI and templates | current implementation |
| `garnet-convert/` | migration assistant | current implementation for stylized Rust/Ruby/Python/Go only; advisory planning covers JavaScript/TypeScript/Swift/Java/C/C++/C#/Perl/Kotlin/Shell/SQL/Other without activating broad conversion; native-boundary and backend-lowering lanes remain planned |
| `garnet-lsp/` | S16 Language Server Protocol precision | source-present rowan-backed implementation for parser/checker diagnostics, hover, go-to-definition, document/workspace symbols, single-folder rename, three code actions, and semantic tokens; S16 precision smoke `scripts/smoke_garnet_lsp_precision.py` proves cross-file function rename, scoped parameter rename, quick fixes, and `capability`/`attribute`/`parameter` token categories over stdio; safe-mode precision and cross-package rename remain v0.8 |
| `garnet-cli/tests/adr_0016_no_model_or_http_closure.rs` | ADR 0016 (D-42) trust-path model boundary | `garnet-suggest-llm/` has been removed from the workspace under ADR 0016 (D-42) so models stay out of the trust path. This test proves `garnet-suggest-llm` is absent from the workspace and no crate in `garnet-cli`'s transitive `Cargo.lock` dependency closure links an HTTP client, an ML runtime, or `garnet-suggest-llm`. Deterministic S10 rules (`garnet check --suggest`) remain authoritative; any future in-language model call remains unimplemented until all ADR 0016 prerequisites hold. |
| `editors/vscode/` | S16 VSCode extension | source-present extension launcher for `garnet-lsp`; local VSIX packaging bundles `server/garnet-lsp` from the release build and now emits `garnet-0.8.3-lsp-precision.vsix` (extension version re-synced to the release line by W-REBUILD RB-0d; CI's packaged-VSIX job emits `garnet-<version>-lsp-mvp-<target>.vsix` with sha256 evidence — the swap of the stale `garnet-0.7.0-lsp-mvp-*` assets on the published v0.8.1 Release remains maintainer-gated); extension commands expose `Garnet: Add @caps annotation`, `Garnet: Refactor long parameter list`, and `Garnet: Add return type annotation`; Marketplace/OpenVSX publication remains open |
| `scripts/garnet_converter_status.py` | converter adoption inventory | current machine-readable truth for active converter lanes, advisory language lanes, native-boundary recommendations, backend-lowering plans, trust boundaries, and the future Garnet-aware assist contract |
| `scripts/garnet_assist_context_pack.py` | Garnet-aware assist context and prompt pack | current machine-readable context bundle plus provider-neutral prompt pack for future provider-backed converter assist; hashes current truth/spec/dogfood docs and preserves advisory-only gates without enabling LLM conversion |
| `scripts/garnet_converter_assist_plan.py` | advisory-language converter assist plan | current deterministic planner for a single source file in an active or advisory converter language; inventories safe-mode, memory, CapCaps, actor/orchestration, shell/process, SQL/data, and migration risks without executing source or enabling LLM conversion |
| `scripts/garnet_converter_llm_feasibility.py` | converter LLM feasibility reporter | current machine-readable decision surface: provider-neutral advisory planning is feasible; autonomous/provider-backed LLM conversion is not active; the reporter now exposes ten advisory-only provider options with provider-backed conversion disabled, source omitted by default, privacy review required, and human approval required before any future provider handoff; Garnet Studio can run the same reporter into a manifested Desktop dogfood bundle without source inclusion |
| `scripts/garnet_converter_advisory_bundle.py` | converter advisory bundle | current provider-neutral handoff bundle that combines feasibility, context, and per-file assist-plan evidence; omits source text by default, requires `--include-source` for explicit local/provider handoff, and does not enable LLM conversion |
| `scripts/garnet_converter_advisory_review.py` | converter advisory review gate | current provider-neutral review gate for advisory bundles; verifies bundle manifests, blocks source-included bundles unless explicitly approved, emits a human-review checklist, and does not enable provider-backed conversion |
| `scripts/garnet_converter_advisory_handoff.py` | converter advisory handoff packet | current provider-neutral final packet builder for a reviewed no-source advisory bundle; refuses blocked/source-included reviews, emits a source-free prompt packet, and does not call a provider or enable conversion |
| `scripts/garnet_mit_readiness_status.py` | MIT/productization objective inventory | current machine-readable truth that the tracked implementation plan is complete while notarization, mobile distribution, promo video, broad converter frontends, LLM assist, and proof/empirics remain open gates; it now exposes separate committed lanes for Windows/WSL Studio smoke, WSL Linux `.deb` package-build evidence, WSL Linux `.deb` install/extract command-smoke evidence, WSL Linux `.rpm` extract command-smoke evidence, WSL Xvfb runtime-start evidence, WSL Xvfb virtual-display window-capture evidence, WSLg system package install/launch evidence, Windows/WSL Studio domain-shell proof, Windows/WSL Studio Release / Readiness shell proof, consolidated Linux/Tauri gate replay, Linux-only seccomp application, native ARM64 Debian CLI install, and native ARM64 Linux Studio build/install/launch; signed Linux distribution, non-ARM64 Linux breadth, broader distro/package coverage, production distribution, and macOS/Windows OS-sandbox application remain unverified |
| `benchmarks/paper_vi_exp3_compiler_as_agent/` | Paper VI Exp 3 harness | harness-only source for S19 compiler-as-agent time-to-fix study design: ten evolving codebase snapshots plus stateless/history-aware runners and aggregate/analyze scripts. It does not claim h3a/h3b/h3c results; executing the study is v0.7.1 work after provider and review gates. |
| `scripts/garnet_mac_side_continuation_status.py` | Mac-side continuation inventory | current machine-readable pulse for which repo, website, converter, evidence, and macOS Studio lanes can still move from this checkout while Apple Developer ID notarization remains account-holder blocked; native ARM64 Linux CLI, seccomp, and Studio proof is committed, so remaining target-system work is Windows signing/ARM64 and broader Linux distribution |
| `scripts/garnet_windows_linux_studio_status.py` | Windows/Linux Studio MVP contract | current machine-readable target-platform contract for the first cross-platform Studio shell: exact action inventory, safe command vectors, Desktop dogfood evidence defaults, language taxonomy, packaging gates, and explicit no-signed-package/no-production-distribution claims; when the native ARM64 Debian CLI install proof, Linux-only seccomp application proof, and native ARM64 Linux Studio build/install/launch proof verify it marks `native-arm64-build-install-launch-verified` while leaving signed Linux distribution, x86_64 Linux breadth, broader distro/package coverage, production release evidence, and Windows signing/ARM64 open |
| `scripts/garnet_seccomp_apply_status.py` | native Linux seccomp application status | committed UTM Debian ARM64 proof that the generated seccomp policy is applied on a real Linux kernel and deterministically traps a denied socket syscall; this is Linux-only OS-sandbox application evidence, not macOS/Windows sandbox application and not a proof that programs are safe |
| `scripts/garnet_native_debian_cli_install_status.py` | native ARM64 Debian CLI install status | committed non-WSL Debian ARM64 proof that the Garnet `.deb` installs as `/usr/bin/garnet`, runs clean CLI smoke, and verifies static plus runtime `@caps` traps from the installed binary; signed/universal Linux packaging remains unverified |
| `scripts/garnet_native_linux_studio_status.py` | native ARM64 Linux Studio status | committed non-WSL Debian ARM64 proof that the Tauri Studio `.deb` builds, installs as `garnet-studio`, passes `--studio-smoke`, and launches under Xvfb on native Linux; signing, non-ARM64 Linux breadth, broader distro/package coverage, and production distribution remain unverified |
| `scripts/smoke_garnet_studio_windows_wsl.py` | Windows/WSL Studio smoke proof | manifest-backed recorder/gate for the Windows Tauri Studio `--studio-smoke` path plus WSL command-contract replay. The Windows row proves the local backend smoke and copied `studio-smoke.json`; the WSL row is execution/portability only, not Linux seccomp, OS-sandbox enforcement, Linux desktop GUI launch, native package proof, signing, winget, Windows ARM64, production, or v1.0 readiness. |
| `scripts/smoke_garnet_studio_linux_wsl_deb.py` | WSL Linux Studio `.deb` package proof | manifest-backed recorder/gate for a WSL-driven Tauri Linux `.deb` build, `dpkg-deb` package inspection, and the Linux binary's non-GUI `--studio-smoke`. This is package-build/command-smoke evidence only; it is not Linux desktop GUI install/launch, clean Linux install, Linux seccomp, OS-sandbox enforcement, signing/SBOM, production, or v1.0 proof. |
| `scripts/smoke_garnet_studio_linux_wsl_deb_install.py` | WSL Linux Studio `.deb` install/extract proof | manifest-backed recorder/gate for WSL `.deb` extraction with `dpkg-deb --extract`, package metadata/contents inspection, extracted binary listing, and the extracted Linux binary's non-GUI `--studio-smoke`. This is package-extract/command-smoke evidence only; it is not Linux desktop GUI install/launch, clean Linux install, privileged system package install, Linux seccomp, OS-sandbox enforcement, signing/SBOM, production, or v1.0 proof. |
| `scripts/smoke_garnet_studio_linux_wsl_rpm.py` | WSL Linux Studio `.rpm` package proof | manifest-backed recorder/gate for WSL `.rpm` creation with `tauri build --bundles rpm`, RPM metadata/content inspection, `rpm2cpio` extraction, extracted binary listing, and the extracted Linux binary's non-GUI `--studio-smoke`. This is package-extract/command-smoke evidence only; it is not Linux desktop GUI install/launch, clean Linux install, privileged system package install, Linux seccomp, OS-sandbox enforcement, signing/SBOM, production, or v1.0 proof. |
| `scripts/smoke_garnet_studio_linux_wsl_xvfb.py` | WSL Linux Studio Xvfb runtime-start proof | manifest-backed recorder/gate for starting an already extracted Linux Tauri Studio binary under WSL `xvfb-run`; timeout exit `124` is the expected pass signal that the process stayed alive until the harness stopped it. This is Xvfb runtime-start evidence only; it is not Linux desktop GUI install/launch, clean Linux install, privileged system package install, Linux seccomp, OS-sandbox enforcement, signing/SBOM, production, or v1.0 proof. |
| `scripts/smoke_garnet_studio_linux_wsl_xvfb_window.py` | WSL Linux Studio Xvfb virtual-display window-capture proof | manifest-backed recorder/gate for starting the extracted Linux Tauri Studio binary under WSL `xvfb-run`, verifying an X11 window tree containing `Garnet Studio`, and capturing a virtual-display screenshot artifact. This is WSL/Xvfb execution evidence only; it is not Linux desktop GUI install/launch, clean Linux install, privileged system package install, Linux seccomp, OS-sandbox enforcement, signing/SBOM, production, or v1.0 proof. |
| `scripts/smoke_garnet_studio_linux_wslg_install_launch.py` | WSLg Linux Studio system package install/launch proof | manifest-backed recorder/gate for building the Linux Tauri `.deb`, installing it through `dpkg -i` inside WSL, verifying `/usr/bin/garnet-studio --studio-smoke`, launching the installed binary through WSLg/X11, recording the `Garnet Studio` window tree, and removing the package afterward. This is WSLg system-package install/launch portability evidence only; it is not clean/non-WSL Linux desktop GUI proof, Linux seccomp, OS-sandbox enforcement, signing/SBOM, production, or v1.0 proof. |
| `scripts/smoke_garnet_studio_domain_shell.py` | Windows/WSL Studio domain-shell proof | manifest-backed recorder/gate for the Studio binary's `--studio-domain-proof-smoke` path on Windows and WSL. The Windows row proves the local Tauri command wrapper can drive the repo Domain Proof Matrix and copy the Studio payload; the WSL row is execution/portability only, not Linux seccomp, OS-sandbox enforcement, clean/non-WSL Linux desktop GUI proof, signing/SBOM, winget, Windows ARM64, production, or v1.0 proof. |
| `scripts/smoke_garnet_studio_release_readiness_shell.py` | Windows/WSL Studio Release / Readiness shell proof | manifest-backed recorder/gate for the Studio binary's `--studio-release-readiness-smoke` path on Windows and WSL. The Windows row proves the local Tauri command wrappers can drive the repo-native status reporters and copy the Studio payload; the WSL row is execution/portability only, not Linux seccomp, OS-sandbox enforcement, clean/non-WSL Linux desktop GUI proof, live GUI screenshot proof, signing/SBOM, winget, Windows ARM64, production, or v1.0 proof. |
| `scripts/smoke_garnet_studio_linux_gate_replay.py` | Linux/Tauri gate replay proof | manifest-backed recorder/gate that replays the current WSL/WSLg package, runtime, display, domain-shell, and release-shell gates from one command. This is a consolidation proof only: WSL/WSLg remains execution/portability evidence, not clean/non-WSL Linux desktop proof, Linux seccomp, OS-sandbox enforcement, signed release, production, or v1.0 proof. |
| `scripts/smoke_garnet_mac_domain_proofs.py` | S107 Mac-Codex domain execution proof | manifest-backed recorder/gate for the independent macOS S105 domain row. The release `garnet` binary runs all six S105 domains, records command stdout/stderr, keeps the accept-path four trust artifacts plus `decision.md`, verifies the transparency-log chain, and records diff-caps refusals, an enforced `@max_depth` trap, the PR-review wedge, and static `mcp-caps` report evidence. Negative/report domains are intentionally unsealed; this is the Mac row for S109 consolidation, not Windows/Linux completion, macOS OS-sandbox enforcement, Wasmtime fuel, production, or v1.0 proof. |
| `scripts/smoke_garnet_mac_cross_os_matrix.py` | S109 Mac cross-OS trap matrix row | manifest-backed recorder/gate for the Mac rows of the S109 trap matrix. It reruns the Mac Stage-V `@max_depth`, `@caps`, and diff-caps-reject gates, compares against committed Windows/WSL baselines, records required OS-independent accept artifacts as byte-identical, and names explicit deltas for absolute-path `diff_caps.txt` text plus full-seal `prelude_hash` drift. This is Mac-row consolidation evidence only; full S109 still waits for an independent Linux S108 enforcement row, and WSL remains execution/portability rather than Linux seccomp or OS-sandbox enforcement. |
| `apps/garnet-studio` | Mac Studio UI proof wrapper | the Release / Readiness panel now includes `Mac Domain Proofs`, a Tauri command that invokes `scripts/smoke_garnet_mac_domain_proofs.py` with the discovered release `garnet` binary and writes target evidence under `target/mac-studio-domain-proofs/`. Committed proof lives under `proofs/mac/studio-ui/` with a macOS app-window screenshot and copied verified six-domain evidence. This is UI-control evidence for the Mac recorder, not Windows/Linux proof ownership, native file-picker-per-domain proof, production enforcement, or v1.0 readiness. The Windows/Linux Tauri shell itself was overhauled by the Studio suite UX pass (see `F_Project_Management/GARNET_STUDIO_SUITE_UX_OVERHAUL_2026_06_12.md`): version stamp single-sourced from the crate at the workspace release version (the `0.1.0` installer-name drift is fixed; guarded by crate + shell tests), a real launch splash, simple/power interface modes with persisted validated settings, hover help across the surface, per-command timeouts with kill + payload caps (full output still lands in the evidence bundle), live `docs/truth.json` tiles replacing hand-written release stats, and an in-app converter output preview via evidence-root-constrained read-only commands. Still a thin local shell: no provider APIs, no new Tauri permissions (`core:default` only), and no platform/proof claim upgrades. |
| `scripts/smoke_garnet_studio_domain_matrix.py` | Windows/Linux Studio domain proof matrix | manifest-backed parse/check/run smoke reporter for 20 current executable examples: 10 canonical MVP domains, signed hot-reload success + expected mismatch rejection, five agent toolbelt workflows, and three agentic design programs. Evidence bundles record JSON/Markdown plus per-command stdout/stderr, with `source_included=false` and `provider_api_called=false`; this does not claim Linux packaging, Windows ARM64, signing, or winget completion. |
| `scripts/garnet_proof_benchmark_status.py` | proof/benchmark/fuzz/empirical inventory | current machine-readable status for existing Criterion benchmark harnesses, the S5 parser fuzz harness, and research protocols; writes manifested JSON/Markdown evidence while keeping the broader benchmark campaign, accumulated fuzz hours, mechanized proof, and external study execution unclaimed |
| `scripts/garnet_benchmark_no_run.py` | benchmark compile evidence | current compile-only benchmark evidence runner for parser/interpreter/memory/VM Criterion harnesses; writes manifest-checked logs and metadata while reporting `not-measured` |
| `C_Language_Specification/GARNET_BYTECODE_v0_1.md` | S2 bytecode surface note | current scaffold spec for the VM opcode families, deterministic serialization format, fallback boundary, and non-claims |
| `C_Language_Specification/GARNET_CAPABILITY_ENFORCEMENT_SCOPE.md` | capability enforcement scope fence (normative) | the exact line between the check-time CapCaps guarantee — which reaches named call chains from annotated functions only, cycles included since the U-117 cure, does not check unannotated bodies, and is not run by `garnet run` at all (U-91) — and the bounded run-time / OS-boundary enforcement: declared/checker-only (0 rows — empty since the D-02 cure moved `time::*` and `uuid` v4/v7 to entry-gated), runtime-gated (0 `Guard::Gate` — empty since the U-91 cure), entry-gated (24 `Guard::GateEntry`, the whole gated surface — the four `memory::*` tiers joined under `mem` in the D-04 cure), declared-only-no-bridge (`ffi`, `net_internal`), unbridged (`net::tcp_listen`/`udp_bind`), OS-sandboxed (Linux-seccomp reference only, `enforced:false`), and caps-invisible (0 rows — empty since the D-04 cure gave `memory::*` registry rows). Names what public copy may and may not say (no "universal `@caps` runtime enforcement", no "no ambient authority, ever"). Written for S114 acceptance condition #4. |
| `C_Language_Specification/GARNET_TRUST_KERNEL_ROLLING_REVIEW.md` | rolling S114 trust-kernel review policy (normative operational) | makes S114 a recurring control: a machine-readable trust-kernel trigger set (checker / interpreter / VM / stdlib registry / wasm runner / CLI authority flows / capability reporters / `/why` + scope table) and the rule that a material trust-kernel change must be accompanied by a review companion (a scoped `S114_ACCEPTANCE.json` update, a `proofs/independent/s114` or `W_TRUST` or `VALIDATION_REPORTS` artifact, or a named `Trust-Kernel-Review:` commit trailer). Gate: `scripts/garnet_trust_kernel_review_status.py --gate`. CI wiring is Jon-only (integrity rule 1). |
| `scripts/garnet_mit_demo_route.py` | MIT demo-route inventory | current machine-readable and Markdown presentation route for a bounded seven-minute MIT walkthrough; ties Objective Pulse, Studio continuation, converter advisory, agentic dogfood, live web/PWA, and blocked-gate closeout together without claiming final MIT/productization completion |
| `scripts/garnet_mit_deck_outline.py` | MIT deck-outline inventory | current machine-readable and Markdown slide outline for an 8-slide MIT reviewer deck; turns the demo route, adoption status, blocked gates, and Desktop evidence boundaries into presentation notes without claiming final MIT/productization acceptance |
| `scripts/garnet_mit_deck_preview.py` | MIT deck-preview artifact | current browser-smokeable HTML/JSON preview generated from the deck outline; packages slide story, evidence, speaker notes, blocked gates, and forbidden claims into a manifested review artifact without claiming final MIT/productization acceptance |
| `scripts/smoke_garnet_mit_deck_preview_browser.mjs` | MIT deck-preview browser smoke | current local Chrome/CDP smoke harness for the generated deck preview; verifies manifested output, desktop/mobile horizontal overflow, self-contained assets, status metrics, boundary copy, and screenshot evidence without claiming human/aesthetic deck approval |
| `scripts/garnet_promo_video_status.py` | promo video readiness contract | current machine-readable storyboard/gate contract for a 30-second HyperFrames promo; visual identity/source surfaces and `docs/promo/` composition source are tied to repo assets, local Desktop MP4/WebM, automated visual-QA, website-export, and site-sync evidence can promote the lane to `public-site-embedded` at 95.0%, while human/aesthetic acceptance remains open; the composition source now exposes a dogfood probe count contract that must match the current matrix inventory |
| `scripts/render_garnet_promo_video.mjs` | promo video render harness | current local Chrome DevTools + `ffmpeg` harness for manifest-backed MP4/WebM/poster render evidence; this is not a substitute for visual QA or website export |
| `scripts/qa_garnet_promo_video.mjs` | promo visual-QA harness | current local `ffprobe`/`ffmpeg` harness for automated metadata and sample-frame QA evidence; this is not a substitute for website export or optional human aesthetic review |
| `scripts/export_garnet_promo_video_site.mjs` | promo website-export harness | current local package step that copies visual-QA-approved MP4/WebM/poster assets, writes an embed snippet, JSON/Markdown evidence, and a manifest without embedding the video on the public site |
| `scripts/sync_garnet_promo_video_site.mjs` | promo public-site sync harness | current local package step that copies verified website-export media into `docs/assets/`, verifies public-site and service-worker references, and writes JSON/Markdown plus manifest evidence without claiming final human/aesthetic acceptance |
| `scripts/garnet_studio_notarization_status.py` | macOS notarization preflight inventory | current machine-readable summary for notarization preflight bundles; preserves blocker/warning evidence, redacts credential values, and explicitly avoids claiming Apple submission or notarization |
| `scripts/garnet_adoption_surface_status.py` | repo/site adoption truth inventory | current machine-readable status linking the public hook, verified use cases, active converter lanes, advisory language lanes, native-boundary labels, LLM-assist boundaries, landing/status page split, and productization gates |
| `F_Project_Management/GARNET_CONVERTER_AND_PLATFORM_STRATEGY.md` | converter/platform strategy | current human-readable strategy for best-fit imports, bad direct-conversion fits, active/advisory/native-boundary menu labels, future Wasm/LLVM lowering, and provider-backed assist options |
| `F_Project_Management/GARNET_v0_5_SLICE_DOGFOOD.md` | v0.5 slice dogfood contracts | daily truth for S1-S10 state transitions, dogfood blocks, and release-gate discipline |
| `F_Project_Management/GARNET_WINDOWS_LINUX_STUDIO_HANDOFF_2026_05_16.md` | Windows/Linux Studio handoff | current executable handoff for Codex Desktop on Windows and Claude Code on Windows to split cross-platform Studio MVP and release/productization gates |
| `F_Project_Management/GARNET_WINDOWS_LINUX_STUDIO_MVP_ARCHITECTURE_2026_05_17.md` | Windows/Linux Studio MVP architecture | slice 1 cross-platform shell architecture and command/evidence contract; keeps Tauri as a candidate dependency rather than a completed shell claim |
| `F_Project_Management/GARNET_APPLE_DISTRIBUTION_WALKTHROUGH_2026_05_16.md` | Apple distribution walkthrough | current operator walkthrough for Apple Developer Program enrollment, Developer ID certificates, notary profile setup, and Garnet notarization evidence; not completed enrollment evidence |
| `docs/status.html` | public readiness status page | current public status page that carries detailed readiness caveats so `docs/index.html` can stay landing-page focused |
| `examples/mvp_*.garnet` | canonical app-level smokes | must parse/check; positive examples must run; S8 `*_mismatch.garnet` examples must fail with the expected diagnostic |
| `examples/{multi_agent_builder,agentic_log_analyzer,safe_io_layer}.garnet` | design-scale examples | `multi_agent_builder`, `agentic_log_analyzer`, and `safe_io_layer` are covered by active agentic matrix probes |
| `A_Research_Papers/` | academic research corpus | normative/research context |
| `B_Four_Model_Consensus/` | consensus/adjudication docs | research context |
| `C_Language_Specification/` | specs, matrices, roadmaps | normative + descriptive status |
| `D_Executive_and_Presentation/` | decks and presentation artifacts | communication material |
| `research/README.md` | canonical research-corpus root map | preserves the live A–F paths until a dedicated link-checked migration; indexes the canonical June reassessment, directives ledger, and quarterly-watch contract |
| `F_Project_Management/` | handoffs and verification history | historical/current project management |
| `archive/` | superseded historical material | audit trail only |
| `.omx/`, `.garnet-cache/`, `target/`, `dist/` | local workflow/build output | scratch/generated, not source truth |

## Tracked Surfaces For v0.5 Roadmap

| Surface | Governs | Verification |
|---|---|---|
| `F_Project_Management/v0_5_ROADMAP_INDEX.md` | roadmap table of contents | review before new language-completion work |
| `F_Project_Management/GARNET_LANGUAGE_COMPLETION_IMPLEMENTATION_PLAN.md` | canonical completion ledger and milestone plan | each milestone must activate or preserve conformance gates |
| `F_Project_Management/ROADMAPS/GARNET_v0_5_LANGUAGE_COMPLETION_ROADMAP.md` | seven-phase implementation plan | `cargo test -p garnet-cli --test conformance_phase_gates` |
| `F_Project_Management/DOGFOOD/GARNET_v0_5_DOGFOOD_READINESS_PHASE_LOG.md` | dogfood readiness phase ledger | dogfood-readiness Part 1 after each phase |
| `F_Project_Management/GARNET_v0_5_SLICE_DOGFOOD.md` | S1-S10 slice dogfood contracts | update in the same commit as the slice work it tracks |
| `scripts/garnet_mit_readiness_status.py` | broader MIT/productization objective status | `python3 scripts/test_garnet_mit_readiness_status.py`; `python3 scripts/garnet_mit_readiness_status.py` |
| `scripts/garnet_mac_side_continuation_status.py` | Mac-side continuation status and blocked/delegated gate split | `python3 scripts/test_garnet_mac_side_continuation_status.py`; `python3 scripts/garnet_mac_side_continuation_status.py` |
| `scripts/garnet_proof_benchmark_status.py` | proof/benchmark/fuzz/empirical status and manifest bundle | `python3 scripts/test_garnet_proof_benchmark_status.py`; `python3 scripts/garnet_proof_benchmark_status.py --output-dir <bundle>` |
| `scripts/garnet_mit_demo_route.py` | seven-minute MIT demo-route status and blocked-claim closeout | `python3 scripts/test_garnet_mit_demo_route.py`; `python3 scripts/garnet_mit_demo_route.py --output-dir <bundle>` |
| `garnet-cli/tests/conformance_skeleton.rs` | executable conformance handles | `cargo test -p garnet-cli --test conformance_skeleton` |
| `garnet-cli/tests/dogfood_readiness_examples.rs` | semantic MVP output stability | `cargo test -p garnet-cli --test dogfood_readiness_examples` |
| `.github/workflows/ci.yml` `canonical-examples` job | public app proof surface | GitHub Actions on PR |

## Language-Completeness Path

Garnet becomes a complete language/toolchain by turning each partial/deferred
Mini-Spec row into executable conformance tests and implementation work. The
highest-leverage next milestones are:

1. **Conformance suite:** convert the Mini-Spec matrix into test modules with
   implemented rows as passing tests and deferred rows as explicit ignored
   roadmap tests.
2. **Runtime bridge:** close parser/checker/runtime disagreements for user
   types, actor spawning, method dispatch, and richer stdlib methods.
3. **Memory Core productionization:** move from Mnemos reference stores toward
   allocator/runtime semantics described in `MEMORY_CORE_ROADMAP.md`.
4. **Native/release toolchain:** keep the org `v0.4.2` release assets and
   checksums intact as the prior tagged release while `v0.5.0` is now
   published from `13a5805250dc0777ca9212f2214fff5d07247e7b` with release
   assets attached. Post-merge public
   installer source-fallback proof is recorded in
   `/Users/idc2.0/Desktop/dogfood/garnet-v0-5-rc-merged-20260520T121820Z`, and
   Mac-local Cursor/VSIX diagnostic proof is recorded in
   `/Users/idc2.0/Desktop/dogfood/garnet-v0-5-editor-gate-20260520T122611Z`.
   Clean standalone VS Code diagnostic proof using a bundled-server VSIX is
   recorded in
   `/Users/idc2.0/Desktop/dogfood/garnet-v0-5-standalone-vscode-gate-20260520T130303Z`.
   `scripts/package_garnet_vscode_extension.sh` and
   `.github/workflows/vscode-extension.yml` now prepare host-native
   release-backed VSIX assets for `v*` tag pushes, and
   `scripts/verify_org_release_smoke.sh` requires the matching VSIX asset before
   a release smoke can pass. Fresh local M5 evidence is recorded in
   `/Users/idc2.0/Desktop/dogfood/garnet-vscode-release-assets-20260520T133747Z`
   for `garnet-0.5.0-lsp-mvp-darwin-arm64.vsix`; this is release-asset-ready
   local evidence, not publication. The release workflow also stages macOS CLI
   tarballs for `aarch64-apple-darwin` and `x86_64-apple-darwin` and composes
   one release-time `SHA256SUMS` across Linux packages plus those tarballs, so
   the public installer has a Mac release asset to verify after tag publication.
   Fresh local M5 file-backed release-mode evidence is recorded in
   `/Users/idc2.0/Desktop/dogfood/garnet-macos-cli-tarball-release-assets-20260520T135703Z`:
   the `garnet-0.5.0-aarch64-apple-darwin.tar.gz` tarball verified against
   `SHA256SUMS`, installed into an isolated prefix, reported `garnet 0.5.0`,
   then `garnet new --template cli`, `garnet test`, and `garnet run` passed.
   Organization release validation is recorded in
   `/Users/idc2.0/Desktop/dogfood/garnet-v0-5-release-validation-20260520T142443Z`:
   tag workflows `26168679254` and `26168679791` published Linux `.deb`/`.rpm`,
   macOS aarch64/x86_64 CLI tarballs, unified `SHA256SUMS`, and darwin-arm64 /
   linux-x64 VSIX assets; `scripts/verify_org_release_smoke.sh` passed against
   the org release without source fallback; the installed M5 release binary
   passed `garnet new --template cli`, `garnet test`, and
   `garnet run src/main.garnet`; and the release-backed darwin-arm64 VSIX
   installed into isolated standalone VS Code 1.121.0 and showed the injected
   parser diagnostic. Marketplace/OpenVSX publication, signed macOS `.pkg`,
   Apple Developer ID notarization, Windows MSI, and live target-machine runtime
   proof remain separate authority lanes.
5. **Garnet Studio app and web distribution:** build polished local product
   surfaces that reduce terminal-first friction without overstating release
   authority. The macOS workbench opens like a normal app, bundles the Garnet
   CLI plus the agentic matrix, status reporters, current-truth context docs,
   examples, and docs/PWA assets, verifies mounted-DMG copy-install smoke with
   manifest-backed Desktop evidence, and exposes
   health, examples, conversion, release status, agentic stress tests, and
   onboarding. The package script can use `APPLE_DEV_ID_APP` for a
   Developer ID hardened-runtime signature when that identity exists, while a
   notarization preflight records the current Developer ID, hardened-runtime,
   Gatekeeper, and notary credential blockers. A notarization status reporter
   turns that evidence bundle into JSON/Markdown for agents, PRs, and site
   truth without submitting to Apple or exposing credential values. Packaged
   matrix runs set `PYTHONDONTWRITEBYTECODE=1` so Python status reporters do
   not mutate signed app resources after codesign, and source-workspace-only
   cargo probes are recorded as explicit packaged-resource skips instead of
   hidden app failures. The docs site now has a seed
   installable PWA shell with
   manifest, icons, service worker, local HTTP smoke, dependency-free offline
   service-worker behavior simulation, local Chrome DevTools offline smoke,
   packaged-app resource smoke, and CI evidence gate. Do not claim signing,
   notarization, clean-machine Gatekeeper, TestFlight, App Store, mobile app,
   cross-browser certification, or offline IDE completion before those lanes
   are separately verified.
6. **Repo/site adoption surface:** keep the public hook and Garnet website copy
   tied to `scripts/garnet_adoption_surface_status.py` so active converter
   lanes, advisory language lanes, native-boundary recommendations, future
   backend-lowering posture, LLM-assist boundaries, verified use cases, and open
   productization gates remain evidence-backed instead of promotional drift.
   Detailed readiness caveats belong on `docs/status.html`; `docs/index.html`
   should read like a landing page without hiding the machine-readable status
   sources.
7. **Promo/video readiness:** keep the future HyperFrames or Remotion ad lane
   tied to `scripts/garnet_promo_video_status.py` so the storyboard,
   visual identity/source-surface lock, render/visual-QA gates, website export,
   public-site sync, human/aesthetic acceptance, and forbidden claims are
   explicit before a video artifact is treated as final creative.
8. **Agentic dogfood stress:** keep the advanced multi-domain matrix green so
   agents can exercise orchestration, agent toolbelt examples, recovery diagnostics,
   adversarial input boundaries, migration, safe-mode, release-integrity,
   signed-release provenance, macOS
   notarization readiness, docs, app, and memory-analysis surfaces as one
   falsifiable workflow, with macOS CI preserving a downloadable evidence
   artifact for readiness-sensitive PRs. The matrix now records per-domain
   coverage adequacy separately from pass/fail readiness so under-tested
   product surfaces remain visible even when every current probe passes; the
   project-scaffolding domain now exercises all three canonical templates
   (`cli`, `web-api`, and `agent-orchestrator`) through scaffold/run/test
   probes, developer experience covers doc extraction plus formatter check and
   repair behavior, agent toolbelt coverage adds five runnable examples for
   triage routing, capability budgeting, memory recall, release evidence, and
   repair planning, adversarial-boundary coverage rejects parser depth bombs,
   missing entrypoint capability declarations, and unsafe legacy mutable
   declarations in `@safe` code, agent memory/analysis covers parse-time memory declaration
   surfacing plus check/run of the advertised log analyzer, and web/PWA
   productization covers offline-handler, full local-smoke, and local Chrome
   DevTools browser offline probes. Signed-release provenance covers key
   generation, signed deterministic manifests, signature-required unsigned
   manifest rejection, and signed manifest tamper rejection without preserving
   generated private keys in Desktop evidence bundles. The macOS app workbench covers self-test,
   workbench sample smoke against the matrix-built CLI, and XCTest locally
   while richer browser IDE, cross-browser validation, and signed native
   distribution remain separate gates.
   The migration-assistant domain also carries a converter adoption-status
   probe so Rust/Ruby/Python/Go active support, JavaScript/TypeScript/Swift/Java/C/C++/C#/Perl/Kotlin/Shell/SQL/Other
   advisory planning, native-boundary recommendations for C/C++/Objective-C/Assembly/CUDA/platform-specific
   code, Wasm/LLVM-style backend-lowering plans, and gated LLM-assist claims
   remain machine-readable instead of living only in marketing copy. The planned
   Garnet-aware assist contract is provider- and model-optional: it documents
   required context, safe-mode/memory/CapCaps analysis targets, risk inventory,
   review handoff, lineage, sandbox, `garnet check`, dogfood-bundle, and
   human-audit gates without claiming broad or active LLM conversion. The
   deterministic local assist context pack now hashes the current truth, public
   README, Mini-Spec, conformance matrix, and dogfood ledger so a future
   provider-backed assist lane has a concrete context source before any model
   or network dependency is introduced. The deterministic converter assist-plan
   reporter takes an active or advisory language plus one source file and emits
   advisory migration risks, required gates, next steps, JSON/Markdown, and a
   manifest while keeping planned-language conversion inactive. The promo video
   readiness contract now locks the 30-second storyboard, brand assets, and
   source surfaces before the HyperFrames/Remotion composition gate,
   rendered-artifact gate, visual-QA gate, website-export gate, public-site
   sync gate, and forbidden claims can advance toward a shipped ad.
   The MIT-readiness accounting domain also probes
   `scripts/garnet_mit_readiness_status.py`, so agents and public-site copy can
   report `87/87` tracked slices without turning that into a false claim that
   notarization, mobile distribution, promo video, broad converter frontends,
   provider-backed LLM assist, native backend lowering, proof, or empirical
   validation are complete.
9. **Formal/empirical proof:** keep Paper V theorem sketches and Paper VI
   experiments separate from implemented guarantees until tests or proofs land.

The v0.5 seven-phase roadmap is tracked in
`F_Project_Management/GARNET_LANGUAGE_COMPLETION_IMPLEMENTATION_PLAN.md` and
`F_Project_Management/ROADMAPS/GARNET_v0_5_LANGUAGE_COMPLETION_ROADMAP.md`.
As of PR #75, the tracked implementation-plan checkbox ledger is at `87/87`
slices: PR #74 closed Milestone 7 (org `v0.4.2` release published and the
org-backed installer smoke passed, taking the ledger to `86/86`), and PR #75
added the Phase 4BI nil/nil relational const-guard slice (Milestone 4 Step
2ZY), taking it to `87/87`. This closes the current readiness sprint, not the
full language: signed native installers, production allocator-integrated ARC,
full native backend, mechanized proof, and empirical validation remain
post-v0.4.2 lanes. Phases 1-3D added parser parity,
managed block/dynamic/protocol runtime slices, managed actor addresses, bounded
source mailboxes, and a generated actor-orchestrator template. Phase 4A
activates partial safe-mode borrow conformance for direct use-after-move
through `own` parameters and direct `mut`+`borrow` aliasing while preserving
managed ARC behavior. Phase 4B adds unambiguous same-module `own self` method
receiver move tracking and method receiver aliasing. Phase 4C uses simple
declared receiver types to distinguish same-named impl methods. Phase 4D adds
simple field-place tracking so same-field and parent/child `mut`+`borrow`
aliasing are rejected, moved fields cannot be reused, and distinct sibling
fields remain usable. Phase 4E adds conservative wildcard index-place tracking
so indexes of the same receiver conflict, nested index operand expressions stay
checked, and indexes under distinct sibling fields remain distinct.
Phase 4F activates a conservative lifetime-elision subset so reference returns
must tie to exactly one borrowed input lifetime, or to borrowed `self`, while
ambiguous multi-input and no-input reference returns are rejected. Full NLL
region solving, dynamic places, broader drop elaboration, and two-phase borrows
remain deferred. Phase 4G adds a B5 drop-discipline slice that rejects
overlapping places passed to multiple `own` parameters in the same call, while
distinct sibling fields remain usable. Phase 4H adds a first CFG-liveness slice:
safe-mode moves inside direct-returning `if`/`else` branches no longer poison
later code on paths that still continue, while moves in continuing branches
still merge conservatively. Phase 4I extends that first CFG-liveness slice so a
direct `return` terminates block scanning, and moves inside direct-returning
`while`/`loop` bodies do not poison later paths that only exist when the loop
body does not run. Full NLL region solving, nested/non-local terminators,
general loop fixed-point analysis, for-loop fixed-point liveness, dynamic
places, broader drop elaboration, and two-phase borrows remain deferred. Phase
4J adds the matching `for`-loop direct-return slice and restores any outer
binding shadowed by the loop variable after checking the loop body, so a loop
variable cannot erase a prior outer move. Phase 4K applies the same scoped
liveness discipline to `match` arm pattern bindings, so moving a pattern-local
binding does not poison an outer binding with the same name while real outer
moves in match arms still propagate. Phase 4L preserves full `match` arm
blocks in the parser, interpreter, capability walker, knowledge inventory, and
safe-mode borrow checker, so statements before an arm tail expression execute
and participate in move diagnostics instead of being discarded; guarded arms
also merge guard moves that can continue when a guard evaluates false. Phase
4M adds a scoped safe-mode match coverage pass for finite domains: `Bool` and
same-module enum subjects now reject non-exhaustive arms, duplicate covered
arms, and arms after an unguarded catch-all. Phase 4N extends that pass to
finite nested constructor payloads, so distinct nested enum payload arms are
tracked separately and payload wildcards can cover the nested finite domain.
Phase 4O resolves named, glob, module-qualified, and module-relative enum
imports for that coverage pass, so `use Types::{Status}` and `use Types::*`
can match through `Status::Ready` / `Status::Done` without treating every
short enum name as global. Phase 4P adds literal guard reasoning: `if true`
arms count as coverage and `if false` arms are rejected as statically
unreachable while staying non-covering. Phase 4Q adds open-domain literal
reachability for matches whose subject type is not finite: duplicate literal
arms and arms after `_`/catch-all patterns are rejected without claiming
open-domain exhaustiveness. Phase 4R lets immutable local boolean literals and
enum variant initializers drive the same finite-domain `match` coverage without
requiring an explicit local type annotation. Phase 4S extends that evidence to
direct `let mut` initializer and assignment flow, so finite reassignment seeds
coverage and non-finite reassignment clears inferred finite-domain state. Phase
4T adds a conservative `if`/`elsif`/`else` assignment join for that match
domain environment: only domains preserved by every possible branch survive,
and mixed finite/non-finite branch assignments clear stale finite-domain state.
Phase 4U carries that proof through nested `if`/`elsif`/`else` expressions
inside branch bodies only when every nested path definitely assigns the outer
match subject; missing nested `else` paths remain open-domain. Phase 4V makes
compound assignments an explicit invalidation boundary for finite match-domain
evidence, including direct statements and all-branch compound assignment joins,
so operator/type-dependent updates cannot preserve stale `Bool`/enum domains.
Phase 4W conservatively invalidates finite match-domain evidence after possible
`while`/`for`/`loop` body assignments, including conditional body assignments,
while preserving ordered loop-local shadowing. Phase 4X extends that conservative
boundary to `try`/`rescue`/`ensure` writes and prevents uninvoked closure literal
bodies from merging assignment domains into the surrounding flow; safe-mode
`try` rejection remains a separate diagnostic. Phase 4Y conservatively
invalidates finite domains after direct invocation of closure literals. Phase 4Z
extends that proof to directly called local closure-literal bindings. Phase
4AA carries the local closure effect through `if`/`elsif`/`else` expressions
when every branch returns a closure literal. Phase 4AB joins local
closure-effect maps after all-path branch rebinding of closure literals to an
existing binding. Phase 4AC copies known local closure effects through direct
local aliases. Phase 4AD carries known local closure effects through all-path
branch-selected direct aliases while respecting branch-local shadowing. Phase
4AE reuses that proven closure-effect extraction for directly called branch
expressions, so `(if ... { closure } else { closure })(args)` clears stale
finite match-domain evidence while shadowed unknown branch tails stay
conservative. Phase 4AF recognizes immutable local boolean guard constants, so
`let always = true` guards count as coverage and `let never = false` guards are
statically false/non-covering, while mutable guard locals remain unknown. Phase
4AG extends that guard-fact slice to same-module top-level boolean `const`
items, while function parameters with the same name shadow the const fact and
remain non-covering. Phase 4AH extends the same guard-fact evidence through
scoped named and glob imports of top-level boolean `const` items while preserving
function-parameter shadowing. Phase 4AI resolves path-qualified boolean const
guard expressions such as `Flags::ALWAYS` through the same scoped const-fact
index. Phase 4AJ resolves narrow boolean const aliases such as
`Flags::ALWAYS = Core::RAW` through that same index. Phase 4AK folds basic
boolean `not`/`and`/`or` const expressions over already-resolved boolean facts.
Phase 4AL honors decisive left operands for short-circuit `or` and `and` const
expressions without requiring the right operand to resolve.
Phase 4AM folds boolean const equality/inequality comparisons over already
resolved boolean facts.
Phase 4AN applies the same conservative boolean folding directly to match
guard expressions without requiring an alias const.
Phase 4AO folds narrow integer const equality/inequality comparisons in guard
facts. Phase 4AP folds narrow integer const relational comparisons (`<`,
`<=`, `>`, `>=`) over the same guard-fact domain. Phase 4AQ folds narrow
checked integer arithmetic (`+`, `-`, `*`, `/`, `%`, unary `-`) inside that
same guard-fact domain. Phase 4AR carries that integer fact domain through
same-module bare const identifiers and scoped named/glob imports of top-level
integer `const` items while preserving function-parameter shadowing and keeping
broader const comparison deferred. Phase 4AS extends the narrow equality and
inequality fact domain to static symbols and plain non-interpolated strings, so
`:ready` and `"ready"` const guards can be proven true or false while
call-backed/dynamic string interpolation, function-call evaluation, and broader
non-numeric comparison remain deferred. Phase 4AT extends the same
equality/inequality fact domain to `nil`,
so `Core::EMPTY == nil` can count as coverage and `Core::EMPTY != nil` is
statically false/non-covering. Phase 4AU applies runtime-aligned equality
semantics across mixed known literal kinds, so `nil != false` can count as
coverage and `nil == false` is statically false/non-covering.
Phase 4AV extends the literal const-guard fact domain to finite floats and
runtime-aligned int-float equality, so `1.5 == 1.5` and `1 == 1.0` can count as
coverage while false float inequalities are statically false/non-covering and
non-finite float facts remain unknown.
Phase 4AW extends that finite numeric fact domain to runtime-aligned float and
int-float relational comparisons, so `1.5 < 2.0` and `2 <= 2.0` can count as
coverage while false finite-float relational guards are statically
false/non-covering.
Phase 4AX extends finite numeric fact evaluation through checked/runtime-aligned
float arithmetic, so `1.5 + 0.5 == 2.0` and `2 * 1.5 >= 3.0` can count as
coverage while overflow-to-infinity stays unknown.
Phase 4AY carries the same narrow const-expression fact rules through
immutable local guard aliases, so `let always = limit + 1 == 3` can cover a
finite match arm while `let never = limit + 1 < 3` is statically
false/non-covering. Mutable local expression sources remain unknown.
Phase 4AZ resolves path-qualified top-level constants inside those immutable
local guard aliases, so `let always = Core::LIMIT + 1 == 3` can use the same
coverage facts without widening to calls or mutable sources.
Phase 4BA folds static interpolated string const facts whose interpolation
bodies already resolve through the same narrow `ConstFact` evaluator, so
`"re#{"ad"}y"` can compare as `"ready"` while call-backed/dynamic
interpolations stay unknown.
Phase 4BB folds runtime-aligned static string relational guard facts, so
`Core::LABEL < "rust"` can count as coverage while false string comparisons are
statically false/non-covering and mixed string/symbol relational comparisons
stay unknown.
Phase 4BC folds runtime-aligned static boolean relational guard facts, so
`Core::RAW < true` follows the managed runtime's `false < true` ordering while
false boolean relational comparisons become statically false/non-covering and
mixed boolean/nil relational comparisons stay unknown.
Phase 4BI folds runtime-aligned static `nil` relational guard facts, so
`Core::EMPTY <= nil` follows the managed runtime's `nil <=> nil = Equal`
ordering and counts as coverage while `Core::EMPTY < nil` is statically
false/non-covering and mixed nil/integer (and other non-runtime-comparable)
relational facts stay unknown because the runtime raises on them.
Escaped and general higher-order closure call effects plus
broader mutable closure flow remain deferred. Full CFG NLL region solving, loop
fixed-point domain inference, broader mutable/escaped/general higher-order closure invocation/call-effect analysis,
nested/non-local terminators, cross-file/package imports, recursive/open payload
reasoning, non-finite floats, call-backed/dynamic interpolated strings, broader non-boolean non-string non-numeric comparison, broader float edge-case reasoning, function-call, broader
const expression evaluation beyond immutable local aliases and path-qualified const references, broader inference, and broader non-literal guard
reasoning remain deferred.
Phase 5A activates
conservative trait coherence by rejecting exact duplicate trait impls and
orphan-rule violations while preserving impls where
either the trait or the type is local. Phase 5B activates interpreter-level
generic instantiation evidence for generic structs, generic impl methods, and
generic functions. Phase 5C adds a conservative generic-overlap coherence
gate for blanket-vs-concrete and renamed blanket impls, and makes qualified
paths package-aware enough that `Remote::Widget` no longer counts as local
only because a local `Widget` exists. Specialization, imported-package
coherence solving, native monomorphization, and zero-cost guarantees remain
deferred. Phase 6E
adds bounded Memory Core trial-deletion fixtures with trial candidates,
scan-black retained candidates, deterministic finalization-order reporting,
safe-mode affine allocation exclusion, root-buffer/decrement-event scheduling,
allocator-owned root/edge decrement fixtures, rooted retention, unrooted cycle
collection, unrooted acyclic retention, and kind-scheduled cross-kind
collection. Production allocator-integrated ARC and runtime finalizer
invocation remain deferred. Phase 6F adds a cache privacy
gate for compiler-as-agent episode logs: project-local absolute file paths are
recorded as stable relative labels, and external absolute paths are redacted to
`<external>/<file>` so accidental `.garnet-cache/` copies do not leak user,
temp, or CI workspace roots. Phase 6G adds CLI-level cache replay stress:
foreign machine-key episodes in the same cache and copied `.garnet-cache`
episodes are ignored and signaled as untrusted before they can surface stale
failure advice. Phase 6H wires strategy notes through provenance verification,
so copied same-machine `strategies.db` rows without local justifying episodes
are quarantined instead of applied, and adds a bounded concurrent episode-append
stress test. Phase 6I binds each episode to a keyed, non-reversible source-tree
identifier so same-machine `.garnet-cache` copies from another project root are
ignored before prior-failure or strategy advice can apply, and extends the
append stress into a 16-writer bounded soak that preserves valid NDJSON and all
verified records. Phase 6J starts Mnemos Tier 1 allocator integration: the four
Memory Core stores now expose a kind-aware allocator surface with allocation
stats, and policy-configured episodic/semantic stores perform lazy retention
eviction at read/search time. Phase 6K adds a cycle-aware allocator adapter and
has working, episodic, semantic, and procedural stores retain and release
observable roots on write, clear, policy eviction, replacement, and store drop.
Phase 6L adds a fenced episodic text snapshot path with delimiter-safe payload
encoding, malformed-file non-mutation, and cycle-aware root rehydration on
load. Phase 6M adds guarded append-style episodic text log commits: existing
logs are size-bounded and parsed as the store value type before extension,
corrupt, empty, type-invalid, or oversized logs are not carried forward,
projected oversize commits are rejected before file creation, accepted record
data is synced through a temp-file rewrite and rename, and the live store
mutates only after the on-disk commit is accepted. Phase 6N adds the default
typed episodic cache backend boundary at
`.garnet-cache/episodic/episodes.mnemos`: backend appends and loads use fixed
path components under a canonical project root, reject symlink/non-regular
targets, reject oversized loads before allocation, serialize rewrite-based
commits with an OS-backed lockfile on Unix/Windows, anchor Unix backend file
operations to the validated episodic directory handle, keep Unix cache
dirs/files private from creation time, and preserve corrupt/type-invalid
non-mutation behavior. This backend is distinct from the
CLI's signed NDJSON advisory cache and is not trusted compiler input without a
future MAC layer. Phase 6O adds a durability guardrail for the same text-commit
family: after an accepted temp-file rewrite and rename, Unix generic text
commits sync the parent directory and the typed cache backend syncs the
already-validated episodic directory handle. Non-Unix platforms keep the
existing file-sync behavior until a platform-specific directory-sync contract
is added. Phase 6P adds a dependency-free typed-cache source-tree binding:
`episodes.mnemos` records now include a non-path binding for the canonical
project root, and copied typed cache files from another root are rejected
before the live store is mutated. This is replay-hardening evidence, not a
cryptographic MAC. Phase 6Q promotes one root-buffer/finalizer/safe-mode
interaction into the concrete `CycleAwareKindAllocator` surface:
allocator-owned root release can now report buffered collection candidates,
deterministic finalization order, collected nodes, and safe-affine exclusion
without callers manually owning a fixture graph. This is production-facing
allocator evidence, not production ARC completion.
Phase 6R extends this with the allocator-facing buffered edge-removal
collection path: threshold-driven `CycleAwareKindAllocator::remove_edge` now
reports trial candidates, finalization order, collected nodes, and
`root_stats` updates at the wrapper layer across all four `MemoryKind`s,
while safe-affine allocations remain excluded from ARC cycle collection. This
is sibling partial-pass evidence, not production ARC.
Phase 6S adds allocator-owned finalizer logging to the same concrete allocator:
plain `release_root`, `collect_roots`, and `remove_edge` calls now record
deterministic finalization order through a configured finalizer sink without
requiring the caller to pass a callback. This is runtime-finalizer invocation
evidence at the allocator boundary, not user-payload destructor semantics or
full production ARC.
Phase 6U adds an opt-in keyed MAC path for the typed episodic cache backend:
`append_cache_text_with_mac` and `load_cache_text_with_mac` write and verify
BLAKE3-keyed record MACs over the source-tree binding, timestamp, and encoded
payload, rejecting tampered payloads and foreign keys before live store
mutation. The legacy unsigned typed-cache API remains available for backward
compatibility, so this is signed typed-cache evidence rather than a claim that
every Memory Core persistence backend is cryptographically trusted.
Phase 6V promotes that signed-cache trust boundary into the agentic dogfood
matrix with dedicated memory-persistence integrity probes for signed round-trip,
tampered payload rejection, and foreign-key rejection, so future app/source
dogfood bundles exercise the new security surface directly.
Phase 6W extends the same matrix with an `agent adversarial boundaries` domain:
parser depth-budget bomb rejection, missing `main` `@caps` rejection, and
`@safe` legacy `var` rejection. The first strict run after adding the probes
failed `58/60` because two checker diagnostics were asserted on stderr while
the CLI contract reports them on stdout; the corrected strict source matrix
passes `60/60` in Desktop bundle
`/Users/idc2.0/Desktop/dogfood/garnet-agentic-dogfood-20260516-034939`.
Phase 6X closes the packaged-app drift found by the DMG path: the failed
packaged bundle
`/Users/idc2.0/Desktop/dogfood/garnet-agentic-dogfood-20260516-040023`
recorded `57/60` because the bundled matrix attempted source-workspace cargo
tests under `Contents/Resources/Cargo.toml`. The fixed packaged and copied-DMG
matrices accept `60/60` with `skipped=3`, preserving per-probe logs that name
the source-workspace-only boundary while the source checkout continues to run
those signed-cache probes with `skipped=0`. Current Desktop evidence:
`/Users/idc2.0/Desktop/dogfood/garnet-agentic-dogfood-20260516-040631`
(source, `60/60`, `skipped=0`),
`/Users/idc2.0/Desktop/dogfood/garnet-agentic-dogfood-20260516-040415`
(copied app, `60/60`, `skipped=3`), and
`/Users/idc2.0/Desktop/dogfood/garnet-studio-dmg-smoke-20260516-040414`
(DMG install smoke; DMG SHA-256
`e00d8e246fb10e339adf04c98b3f8654d841e8dd709a3ab213bd09cf7f1b34aa`).
Phase 6Y adds deterministic converter assist planning for active/planned
source languages without activating broad conversion: the new per-file reporter
hashes TypeScript or other known source, inventories migration risks, writes
JSON/Markdown plus a manifest, and is covered by three matrix probes. Current
Desktop evidence:
`/Users/idc2.0/Desktop/dogfood/garnet-agentic-dogfood-20260516-042402`
(source, `63/63`, `skipped=0`).
Phase 6Z closes the immediate packaged-app resource drift introduced by that
reporter: `Garnet Studio.app` now stages and chmods
`scripts/garnet_converter_assist_plan.py`, and the mounted-DMG smoke treats it
as a required executable bundled asset before running the copied-app matrix.
Current Desktop evidence:
`/Users/idc2.0/Desktop/dogfood/garnet-agentic-dogfood-20260516-043627`
(source, `63/63`, `skipped=0`),
`/Users/idc2.0/Desktop/dogfood/garnet-agentic-dogfood-20260516-043725`
(packaged app),
`/Users/idc2.0/Desktop/dogfood/garnet-agentic-dogfood-20260516-043735`
(copied app),
`/Users/idc2.0/Desktop/dogfood/garnet-studio-dmg-smoke-20260516-043735`
(DMG install smoke; DMG SHA-256
`be625f7cff7500d67223de47fdeb195e2e59876ecd2968f06976d5971ef5e8b3`).
Phase 6AA makes that packaged assist-plan capability visible in the macOS
workbench: the Converter panel now offers an `Assist Plan` action, can target
planned languages such as TypeScript/JavaScript/Swift/Java/C++/C#, and keeps
the normal `Convert` action limited to the active deterministic converter
frontends. This remains deterministic planning evidence, not provider-backed
LLM conversion or broad planned-language conversion. Current Desktop evidence:
`/Users/idc2.0/Desktop/dogfood/garnet-agentic-dogfood-20260516-045430`
(packaged app),
`/Users/idc2.0/Desktop/dogfood/garnet-agentic-dogfood-20260516-045440`
(copied app), and
`/Users/idc2.0/Desktop/dogfood/garnet-studio-dmg-smoke-20260516-074816`
(DMG install smoke; DMG SHA-256
`64bafd2ae61f79a156c7715e23b857f6a95b190d1a84bb491e736d06935b5b2f`).
Phase 6AB adds a local Codex Run-button path for the Studio workbench:
`script/build_and_run.sh` builds the SwiftPM package, stages
`dist/Garnet Studio.app`, launches it as a real macOS app bundle, and supports
`--verify`, `--debug`, `--logs`, and `--telemetry`; `.codex/environments/environment.toml`
wires the Codex app `Run` action to that script. Verified local evidence:
`python3 scripts/test_garnet_studio_run_button.py` and
`./script/build_and_run.sh --verify`.
Phase 6AC aligns the repo/site adoption surface with that app work: the public
site now has a `Garnet Studio workbench` section for Codex Run,
`dist/Garnet Studio.app`, and planned-language `Assist Plan`, while
`scripts/garnet_adoption_surface_status.py` ties the same hook to source
evidence. This is site/current-truth UX, not a notarization, broad converter,
or provider-backed LLM conversion claim. Verified local evidence:
`python3 scripts/test_garnet_adoption_surface_status.py`,
`scripts/smoke_garnet_web_pwa.sh --copy-to-desktop --strict`,
`scripts/smoke_garnet_web_pwa_offline.mjs --docs-dir docs --output target/service-worker-offline-check-phase6ac.json`,
and a Browser smoke of `http://127.0.0.1:8765/index.html#studio`.
Phase 6AD promotes that site truth into the live Pages smoke contract:
`scripts/smoke_garnet_pages_pwa.sh` now treats missing `Garnet Studio
workbench`, Codex Run, `dist/Garnet Studio.app`, `Assist Plan`, or
`Continuation Pulse` copy as a strict blocker, and
`.github/workflows/web-pwa-readiness.yml` runs
`python3 scripts/test_smoke_garnet_pages_pwa.py` so PRs cannot weaken the live
deployment guard while still avoiding a live-domain dependency in PR CI.
Verified evidence includes `python3 scripts/test_smoke_garnet_pages_pwa.py`,
`scripts/smoke_garnet_pages_pwa.sh --copy-to-desktop --strict`, and Desktop
bundle `/Users/idc2.0/Desktop/dogfood/pages-pwa-readiness-20260516-053350`.
Phase 6AE makes the future converter-assist lane easier to hand to a model or
agent without making it active: `scripts/garnet_assist_context_pack.py` now
emits a provider-neutral prompt contract and `garnet-assist-prompt-pack.md`
alongside the hashed context pack. The prompt explicitly forbids source
execution, active-conversion claims, broad planned-language support claims, and
unchecked safe-output claims while requiring lineage, `@sandbox`, `garnet
check`, dogfood bundle, and human audit gates. The refreshed agentic dogfood
matrix passes `64/64` with `skipped=0` in Desktop bundle
`/Users/idc2.0/Desktop/dogfood/garnet-agentic-dogfood-20260516-054543`.
Phase 6AF broadens planned-language assist-plan dogfood without broadening
conversion: JavaScript, Swift, Java, and C++ fixtures now exercise web-agent,
Apple-app, JVM-service, and native-memory migration risks through the same
advisory reporter. Java `CompletableFuture`/executor-style orchestration terms
are recognized as actor/orchestration risks, and the source-checkout matrix
passes `68/68` with `skipped=0` in Desktop bundle
`/Users/idc2.0/Desktop/dogfood/garnet-agentic-dogfood-20260516-055816`.
Phase 6AG starts the promo/ad productization lane without overclaiming it:
`scripts/garnet_promo_video_status.py` defines the requested 30-second
storyboard and render/visual-QA/website gates while explicitly reporting that
no rendered promo video or website-ready export exists. Phase 6AH then locks
the visual identity and source-surface packet for the future render by hashing
canonical logo/PWA icon assets and proving the public site, Garnet Studio,
agentic dogfood matrix, and MIT readiness reporter surfaces are present. Phase
6AI adds `docs/promo/DESIGN.md` plus a HyperFrames-compatible
`docs/promo/composition.html` that registers the `garnet-promo-main` timeline
for a 30-second composition source. The promo lane now reports
`composition-ready` at 50.0%; the source-checkout matrix passes `73/73` with
`skipped=0` in Desktop bundle
`/Users/idc2.0/Desktop/dogfood/garnet-agentic-dogfood-20260516-065332`.
Phase 6AJ adds `scripts/render_garnet_promo_video.mjs`, a local headless
Chrome/CDP plus `ffmpeg` harness that renders the composition into
manifest-backed MP4, WebM, poster, JSON, and Markdown artifacts. Local Desktop
evidence at `/Users/idc2.0/Desktop/dogfood/garnet-promo-video` verifies
30.000-second 1920x1080 MP4/WebM renders at 12 fps, and the source-checkout
matrix adds a sixth promo-video probe and passes `74/74` with `skipped=0` in
Desktop bundle
`/Users/idc2.0/Desktop/dogfood/garnet-agentic-dogfood-20260516-071841`.
Visual QA, website-ready export, and repo/site overclaim checks remain open
gates.
Phase 6AK adds `scripts/qa_garnet_promo_video.mjs`, an automated visual-QA
evidence harness that verifies MP4/WebM metadata, extracts three representative
frames, writes JSON/Markdown plus `MANIFEST.sha256`, and promotes the local
promo lane to `visual-qa-ready` at 80.0% only while website export remains
open. Local visual-QA evidence lives at
`/Users/idc2.0/Desktop/dogfood/garnet-promo-video-visual-qa`; the current
source-checkout matrix passes `75/75` with `skipped=0` in Desktop bundle
`/Users/idc2.0/Desktop/dogfood/garnet-agentic-dogfood-20260516-074756`, and
the refreshed copied-DMG evidence lives at
`/Users/idc2.0/Desktop/dogfood/garnet-studio-dmg-smoke-20260516-074816` for
DMG SHA-256
`64bafd2ae61f79a156c7715e23b857f6a95b190d1a84bb491e736d06935b5b2f`. The
current MIT/productization objective reports 57.3% when that local evidence is
present.
Phase 6AL adds `scripts/export_garnet_promo_video_site.mjs`, a website-export
package harness that requires the visual-QA bundle, copies MP4/WebM/poster
assets, writes `embed-snippet.html`, JSON/Markdown evidence, and
`MANIFEST.sha256`, and promotes the local promo lane to `website-export-ready`
at 90.0% without claiming public-site embedding. Local export evidence lives at
`/Users/idc2.0/Desktop/dogfood/garnet-promo-video-website-export`; the current
source-checkout matrix passes `76/76` with `skipped=0` in Desktop bundle
`/Users/idc2.0/Desktop/dogfood/garnet-agentic-dogfood-20260516-074756`, the
refreshed copied-DMG evidence lives at
`/Users/idc2.0/Desktop/dogfood/garnet-studio-dmg-smoke-20260516-074816` for
DMG SHA-256
`64bafd2ae61f79a156c7715e23b857f6a95b190d1a84bb491e736d06935b5b2f`, and the
current MIT/productization objective reports 58.2% when that local evidence is
present.
Phase 6AM adds `scripts/sync_garnet_promo_video_site.mjs`, a public-site sync
harness that requires the website-export evidence bundle, copies the verified
MP4/WebM/poster assets into `docs/assets/`, verifies the public site and
service worker reference those files, and writes
`promo-site-sync-data.json`, `promo-site-sync-report.md`, and
`MANIFEST.sha256`. Local site-sync evidence lives at
`/Users/idc2.0/Desktop/dogfood/garnet-promo-video-site-sync`; with render,
visual-QA, website-export, and site-sync evidence present,
`scripts/garnet_promo_video_status.py` reports `public-site-embedded` at 95.0%
and `scripts/garnet_mit_readiness_status.py` reports the broader objective at
58.6%. The source-checkout matrix passes `88/88` with `skipped=0` in Desktop
bundle `/Users/idc2.0/Desktop/dogfood/garnet-agentic-dogfood-20260516-090352`;
the refreshed copied-DMG evidence lives at
`/Users/idc2.0/Desktop/dogfood/garnet-studio-dmg-smoke-20260516-090543` for
DMG SHA-256
`72af0dc3155fb9c7897167645b10ed4f3caca0b7680bd15a40826cc06d8cc720`.
Human/aesthetic acceptance remains open; this is still not final
marketing acceptance, notarized distribution, mobile distribution, provider-backed
LLM conversion, or full MIT/productization completion.
Phase 6AN adds the missing visible progress pulse to the public site: the
`By the Numbers` section now surfaces the current local MIT/productization
objective checkpoint (`58.6%`) next to the `87/87` tracked-slice completion
claim and lists the open notarization, mobile, LLM-assist, broad-converter, and
promo human-review gates. `python3 scripts/test_garnet_mit_readiness_status.py`
now fails if the public site hides that pulse or confuses tracked-plan
completion with full productization completion.
Phase 6AO moves the converter-stage LLM question into an executable feasibility
gate: `scripts/garnet_converter_llm_feasibility.py` reports that
provider-neutral advisory planning is feasible while autonomous/provider-backed
LLM conversion remains inactive and blocked on secure runtime, deterministic
frontend, lineage, `@sandbox`, `garnet check`, dogfood, and human-audit gates.
The agentic matrix now covers C, C#, and Perl assist-plan fixtures in addition
to JavaScript, TypeScript, Swift, Java, and C++, so the planned-language
advisory surface matches the currently advertised adoption set without making
those languages active converters. Local evidence passes `84/84` with
`skipped=0` in Desktop bundle
`/Users/idc2.0/Desktop/dogfood/garnet-agentic-dogfood-20260516-084611`.
Phase 6AP adds the provider-neutral converter advisory bundle: `scripts/garnet_converter_advisory_bundle.py`
combines the LLM feasibility gate, deterministic context pack, and per-file
assist plan into one manifested handoff package for local agent/model review.
It keeps conversion inactive, omits source text by default, requires
`--include-source` before embedding source, and preserves lineage, `@sandbox`,
`garnet check`, dogfood, and human-audit gates. The agentic matrix now includes
a four-probe `converter advisory bundle` domain and passes `88/88` with
`skipped=0` in Desktop bundle
`/Users/idc2.0/Desktop/dogfood/garnet-agentic-dogfood-20260516-090352`.
Phase 6AQ makes that advisory bundle visible from the macOS Studio converter
panel: `Advisory Bundle` writes a manifested local handoff package through the
same packaged/source script locator as the existing planned-language assist
lane under `~/Desktop/dogfood/`, while preserving the no-`--include-source`
default privacy boundary and keeping transient source input outside the
preserved bundle. The
agentic matrix now adds a three-probe `converter advisory bundle UX` domain.
It preserved the useful failed `88/91` run at
`/Users/idc2.0/Desktop/dogfood/garnet-agentic-dogfood-20260516-091859` where
the new probes incorrectly read the Studio source relative to the temporary
work directory, then passed `91/91` with `skipped=0` in Desktop bundle
`/Users/idc2.0/Desktop/dogfood/garnet-agentic-dogfood-20260516-091949`.
The refreshed web/PWA evidence lives at
`/Users/idc2.0/Desktop/dogfood/web-pwa-readiness-20260516-092247`; refreshed
packaged app/DMG evidence lives at
`/Users/idc2.0/Desktop/dogfood/garnet-studio-dmg-smoke-20260516-092317` for
DMG SHA-256
`f40375e301f785b87091494a1e1e12cdedf5c46eb4b10f1a62525438244f5e09`.
Phase 6AR tightens the same Studio action so app-created advisory bundles land
under `~/Desktop/dogfood/garnet-studio-advisory-bundle-<stamp>` by default,
instead of disappearing into anonymous temporary storage; the source input file
remains temporary and is not preserved in that evidence bundle. The refreshed
source-checkout matrix passes `91/91` with `skipped=0` in Desktop bundle
`/Users/idc2.0/Desktop/dogfood/garnet-agentic-dogfood-20260516-093319`;
refreshed web/PWA evidence lives at
`/Users/idc2.0/Desktop/dogfood/web-pwa-readiness-20260516-093333`; refreshed
packaged app/DMG evidence lives at
`/Users/idc2.0/Desktop/dogfood/garnet-studio-dmg-smoke-20260516-093402` for
DMG SHA-256
`8a64b563a9a6b7de976d2d479ecabe52eed9b0e08f311a05643a2a3351823d4c`.
Phase 6AS adds `scripts/garnet_converter_advisory_review.py`, a provider-neutral
review gate for manifested advisory bundles. It verifies the bundle manifest,
confirms the default no-source privacy boundary, blocks source-included bundles
unless explicitly approved, and emits the human-review checklist required before
any model/agent handoff can turn into candidate implementation work. The
agentic matrix adds a three-probe `converter advisory review` domain for
current truth, source-included blocking, and review-manifest evidence; the
refreshed source-checkout matrix passes `94/94` with `skipped=0` in Desktop
bundle `/Users/idc2.0/Desktop/dogfood/garnet-agentic-dogfood-20260516-100014`;
the packaged app/DMG smoke passes in
`/Users/idc2.0/Desktop/dogfood/garnet-studio-dmg-smoke-20260516-100034` for
DMG SHA-256
`793aaec45055c338fda45386006f545356b4d0a2adad79ad8e6048ef012dee36`.
Phase 6AT makes that review gate available from Garnet Studio. The Converter
panel now exposes `Advisory Review`, which creates a default no-source advisory
bundle, runs `garnet_converter_advisory_review.py`, and preserves the review
report under `~/Desktop/dogfood/garnet-studio-advisory-review-<stamp>` before
any model/agent handoff. The agentic matrix adds a three-probe `converter
advisory review UX` domain for the Studio action, runner, and Desktop evidence
path; the refreshed source-checkout matrix passes `97/97` with `skipped=0` in
Desktop bundle
`/Users/idc2.0/Desktop/dogfood/garnet-agentic-dogfood-20260516-101247`;
refreshed web/PWA evidence lives at
`/Users/idc2.0/Desktop/dogfood/web-pwa-readiness-20260516-101246`;
the packaged app/DMG smoke passes in
`/Users/idc2.0/Desktop/dogfood/garnet-studio-dmg-smoke-20260516-101312` for
DMG SHA-256
`68babfa7974a4b31173651eee27f0e5f6844637486478c42802b53bd34a80863`.
Phase 6AU exposes the repo-native MIT/productization percentage from the app:
the Studio Release panel now includes `Objective Pulse`, which locates and runs
`scripts/garnet_mit_readiness_status.py --format markdown` from packaged
resources, `GARNET_REPO_ROOT`, or the source checkout. This keeps the visible
overall objective percentage separate from the complete tracked-slice ledger
instead of hardcoding a final-completion claim. The agentic matrix adds a
three-probe `MIT objective pulse UX` domain for the Studio action, runner, and
truth copy; the refreshed source-checkout matrix passes `100/100` with
`skipped=0` in Desktop bundle
`/Users/idc2.0/Desktop/dogfood/garnet-agentic-dogfood-20260516-102355`;
refreshed web/PWA evidence lives at
`/Users/idc2.0/Desktop/dogfood/web-pwa-readiness-20260516-102355`;
the packaged app/DMG smoke passes in
`/Users/idc2.0/Desktop/dogfood/garnet-studio-dmg-smoke-20260516-102422` for
DMG SHA-256
`88c1cbe96fe3bc3fa38d44fcf574970400e7739156bb569106790d4e801a22b6`.
Phase 6AV adds `scripts/garnet_converter_advisory_handoff.py`, the final
provider-neutral packet builder before a human chooses to hand converter
advisory context to an agent or model. It consumes a manifested advisory bundle
and its review-gate output, refuses blocked or source-included reviews, emits a
source-free handoff prompt, and preserves provider-backed/autonomous conversion
as inactive. The agentic matrix adds a three-probe `converter advisory handoff`
domain for current truth, source-included blocking, and manifested output. This
is a safer handoff surface, not provider-backed LLM conversion, broad planned
language conversion, or a claim that candidate output is safe before lineage,
`@sandbox`, `garnet check`, dogfood evidence, and human audit. Current
source-checkout evidence passes `103/103` with `skipped=0` in Desktop bundle
`/Users/idc2.0/Desktop/dogfood/garnet-agentic-dogfood-20260516-103651`;
refreshed web/PWA evidence lives at
`/Users/idc2.0/Desktop/dogfood/web-pwa-readiness-20260516-103731`;
the packaged app/DMG smoke passes in
`/Users/idc2.0/Desktop/dogfood/garnet-studio-dmg-smoke-20260516-103813` for
DMG SHA-256
`396c5afc7e5409fc9977d0dcd582a363851f65f1479ceb7be8f1c838d94cb932`.
Phase 6AW makes that final packet reachable from Garnet Studio without
weakening the boundary. The Converter panel now exposes `Advisory Handoff`,
which creates the default no-source advisory bundle, runs the review gate, then
packages only the reviewed no-source context under
`~/Desktop/dogfood/garnet-studio-advisory-handoff-<stamp>`. The agentic matrix
adds a three-probe `converter advisory handoff UX` domain for the app action,
runner, and Desktop evidence path; current source-checkout evidence passes
`106/106` with `skipped=0` in Desktop bundle
`/Users/idc2.0/Desktop/dogfood/garnet-agentic-dogfood-20260516-105145`;
refreshed web/PWA evidence lives at
`/Users/idc2.0/Desktop/dogfood/web-pwa-readiness-20260516-105458`; the
packaged app/DMG smoke passes in
`/Users/idc2.0/Desktop/dogfood/garnet-studio-dmg-smoke-20260516-105515` for
DMG SHA-256
`3eaee71e813a67c299411ba981eb6588a299e7ea8e7698317c6d18911423dee8`.
This is still provider-neutral handoff packaging, not provider-backed LLM
conversion or trusted candidate output before lineage, `@sandbox`,
`garnet check`, dogfood evidence, and human audit.
Phase 6AX aligns the converter/productization strategy after the advisory
handoff lane. `scripts/garnet_converter_status.py`,
`scripts/garnet_converter_llm_feasibility.py`, and
`scripts/garnet_adoption_surface_status.py` now preserve a three-label language
menu: active deterministic conversion for Rust/Ruby/Python/Go, advisory
planning for JavaScript/TypeScript/Swift/Java/C/C++/C#/Perl/Kotlin/Shell/SQL/Other,
and native-boundary recommendations for C/C++/Objective-C/Assembly/CUDA/platform-specific
code. The new strategy doc records why best-fit imports map to high-level
product logic, agent orchestration, policy, memory, and capability surfaces
while bad direct-conversion fits depend on ABI, layout, timing, hardware, or
platform runtime fidelity. The same slice records the longer-term two-way
architecture: Garnet can import high-level logic where it fits and later lower
Garnet code toward Wasm/LLVM-style native targets after backend evidence exists,
without pretending source-to-source conversion preserves low-level behavior.
`docs/index.html` now stays landing-page oriented while `docs/status.html`
carries detailed readiness gates, and the Windows/Linux plus Apple distribution
handoffs tell future Windows Codex, Claude Code, and account-owner work exactly
which claims remain credential- or platform-gated. This is a truth/architecture
slice, not provider-backed LLM conversion, implemented C/C++/Objective-C/CUDA
translation, App Store release, signed Windows package, or native compiler
backend evidence. Current source-checkout evidence passes `106/106` with
`skipped=0` in Desktop bundle
`/Users/idc2.0/Desktop/dogfood/garnet-agentic-dogfood-20260516-124251`;
refreshed web/PWA evidence lives at
`/Users/idc2.0/Desktop/dogfood/web-pwa-readiness-20260516-124308`; and Swift
Studio tests pass `26/26`.
Phase 6AY records the post-PR #141 Mac-side continuation boundary as a
repo-native reporter. `scripts/garnet_mac_side_continuation_status.py`
pulls the live MIT/productization percentage from
`scripts/garnet_mit_readiness_status.py`, then separates lanes that can still
move from this macOS checkout from externally blocked or delegated lanes:
the reusable `Navigata1/dogfood-readiness` skill repo is published and usable,
unsigned/local Garnet Studio quality, website/status/presentation work,
converter advisory quality, and proof/benchmark evidence remain Mac-actionable,
while Apple Developer ID notarization stays account-holder blocked and
Windows/Linux Studio runtime proof stays target-platform delegated. The agentic
matrix now carries a `Mac-side continuation accounting` probe so future goal
prompts and public status copy cannot turn local actionability into notarized,
Windows/Linux, provider-backed LLM, or native-backend completion claims. The
standalone dogfood-readiness toolkit is a portable PR/product evidence gate,
not a replacement for project-specific CI, security review, or human release
approval.
Phase 6AZ makes that same continuation boundary visible inside Garnet Studio:
the Release panel now exposes `Continuation Pulse`, which locates and runs
`scripts/garnet_mac_side_continuation_status.py --format markdown` from
packaged resources, `GARNET_REPO_ROOT`, or the source checkout. The app keeps
`87/87` tracked-plan completion, the broader `58.6%` MIT/productization pulse,
Mac-actionable lanes, Apple Developer ID notarization blockers, and
Windows/Linux Studio delegation visibly separate. The agentic dogfood matrix
now carries a three-probe `Mac continuation pulse UX` domain, and local
source-checkout evidence passes `110/110` with `skipped=0` in Desktop bundle
`/Users/idc2.0/Desktop/dogfood/garnet-agentic-dogfood-20260516-164602`.
The packaged app/DMG smoke stages the continuation reporter and passes in
`/Users/idc2.0/Desktop/dogfood/garnet-studio-dmg-smoke-20260516-164632` for
DMG SHA-256
`4a7fbd77361e6c4d684032fc5f486e3b1abd40598b8bf87f9178b88c657e397e`.
This is unsigned/local Mac productization evidence, not Developer ID
notarization, App Store distribution, Windows/Linux runtime proof,
provider-backed LLM conversion, or native backend lowering.
Phase 6BA carries the Studio continuation boundary back onto the public landing
surface without turning the landing page into an internal caveat wall:
`docs/index.html` now names `Continuation Pulse` in the Studio workbench hook,
and `scripts/smoke_garnet_pages_pwa.sh` treats that copy as part of the
Studio adoption contract. Local Pages evidence against this source checkout
passes with blockers/warnings at zero in
`/Users/idc2.0/Desktop/dogfood/pages-pwa-readiness-20260516-165857`, and
refreshed local web/PWA evidence passes in
`/Users/idc2.0/Desktop/dogfood/web-pwa-readiness-20260516-165857`.
This is public-site source and local smoke evidence; live `garnet-lang.org`
publication remains a post-merge Pages deployment verification step.
Phase 6BB adds a bounded MIT demo route as repo-native presentation evidence.
`scripts/garnet_mit_demo_route.py` reads the current MIT/productization,
tracked-slice, and Mac-side continuation reporters, then emits JSON/Markdown
for a seven-minute route through Objective Pulse, Garnet Studio continuation,
converter advisory handoff, source-checkout dogfood, public web/PWA evidence,
and blocked-gate closeout. The route explicitly forbids claims about Developer
ID notarization, Windows/Linux Studio runtime proof, provider-backed LLM
conversion, native backend lowering, mobile distribution, production-ready
language status, or final MIT/productization acceptance. The agentic dogfood
matrix now carries a three-probe `MIT demo route` domain and passes `113/113`
with `skipped=0` in Desktop bundle
`/Users/idc2.0/Desktop/dogfood/garnet-agentic-dogfood-20260516-171902`.
Standalone route evidence verifies in
`/Users/idc2.0/Desktop/dogfood/garnet-mit-demo-route-20260516-171836`.
Packaging resource tests now require the reporter to be copied and executable
inside Garnet Studio DMGs, and packaged app/DMG evidence passes in
`/Users/idc2.0/Desktop/dogfood/garnet-studio-dmg-smoke-20260516-172150` for
DMG SHA-256
`52fec2da40597de6dbaecb4b21562cf19007e4ec584f0f8174545f9bd13fe9f3`.
Notarization and cross-platform runtime proof remain separate
blocked/delegated gates.
Phase 6BC exposes that same demo route inside the macOS Studio Release panel:
`Demo Route` runs the packaged or source `garnet_mit_demo_route.py` reporter,
writes a manifested `garnet-studio-mit-demo-route-<stamp>` bundle under
`~/Desktop/dogfood/`, and prints the output path in the Studio console. This
keeps MIT rehearsal material available from the app without claiming final
acceptance, Developer ID notarization, Windows/Linux runtime proof,
provider-backed LLM conversion, or native backend lowering. SwiftPM tests cover
the bundled locator, runner command, and Desktop evidence path; the agentic
matrix adds a three-probe `MIT demo route UX` domain and passes `116/116` with
`skipped=0` in Desktop bundle
`/Users/idc2.0/Desktop/dogfood/garnet-agentic-dogfood-20260516-174234`.
The route-shaped Desktop bundle verifies in
`/Users/idc2.0/Desktop/dogfood/garnet-studio-mit-demo-route-20260516-224439`;
packaged app/DMG smoke passes in
`/Users/idc2.0/Desktop/dogfood/garnet-studio-dmg-smoke-20260516-174457`;
and local Pages/Web PWA smokes pass with blockers/warnings at zero in
`/Users/idc2.0/Desktop/dogfood/pages-pwa-readiness-20260516-174644` and
`/Users/idc2.0/Desktop/dogfood/web-pwa-readiness-20260516-174627`.
Production allocator-integrated ARC, broad
pluggable persistence backends, and extended release-duration soak remain
follow-up work.
Phase 6BD adds a repo-native MIT deck outline as presentation evidence:
`scripts/garnet_mit_deck_outline.py` reads the current demo route, adoption
surface, MIT readiness, and tracked-slice reporters, then emits JSON/Markdown
for an 8-slide reviewer sequence covering current truth, the language hook,
Garnet Studio, converter advisory strategy, dogfood evidence, web/PWA surface,
blocked gates, and next slices. The outline is manifested when written to an
output directory and is staged into packaged Studio resources so packaged
agentic-matrix smoke keeps working. It explicitly preserves the boundary that
the deck is a presentation planning artifact, not full MIT/productization
completion, Developer ID notarization, Windows/Linux runtime proof,
provider-backed LLM conversion, native backend lowering, mobile distribution,
or final acceptance.
Phase 6BE exposes that deck outline from Garnet Studio's Release panel:
`Deck Outline` runs the packaged or source `garnet_mit_deck_outline.py`
reporter, writes a manifested `garnet-studio-mit-deck-outline-<stamp>` bundle
under `~/Desktop/dogfood/`, and prints the output path in the Studio console.
SwiftPM tests cover the bundled locator, runner command, and Desktop evidence
path, and the agentic matrix adds a three-probe `MIT deck outline UX` domain.
This is still presentation/evidence UX only, not final acceptance,
notarization, Windows/Linux runtime proof, provider-backed conversion, native
backend lowering, or mobile distribution.
Phase 6BF adds a repo-native MIT deck preview artifact:
`scripts/garnet_mit_deck_preview.py` renders the deck outline into a
self-contained HTML review deck plus JSON and outline Markdown, writes a
verified `MANIFEST.sha256` when bundled, and keeps blocked gates plus forbidden
claims visible inside the artifact. The agentic matrix adds a `MIT deck
preview` domain for current truth, HTML content, output contract, and verified
manifest evidence. This is a browser-smokeable preview artifact, not final
MIT/productization acceptance, a human/aesthetic deck approval, notarization,
Windows/Linux runtime proof, provider-backed conversion, native backend
lowering, or mobile distribution.
Phase 6BG exposes that deck preview from Garnet Studio's Release panel:
`Deck Preview` runs the packaged or source `garnet_mit_deck_preview.py`
reporter, writes a manifested `garnet-studio-mit-deck-preview-<stamp>` bundle
under `~/Desktop/dogfood/`, and prints the output path in the Studio console.
SwiftPM tests cover the bundled locator, HTML runner command, and Desktop
evidence path; packaging-resource tests stage the reporter into the unsigned
local DMG; and the agentic matrix adds a three-probe `MIT deck preview UX`
domain. This remains presentation/evidence UX only, not human/aesthetic deck
approval, notarization, Windows/Linux runtime proof, provider-backed conversion,
native backend lowering, mobile distribution, or final acceptance.
Phase 6BH promotes that Studio action into packaged-app smoke evidence:
`GarnetStudio --mit-deck-preview-smoke` runs the packaged or source deck-preview
reporter, writes the preview bundle to an explicit smoke output directory, and
fails if the HTML, JSON, outline Markdown, or manifest output is missing. The
mounted-DMG smoke now runs that command against the copied app bundle and
preserves the generated `studio-deck-preview/` directory inside the DMG smoke
evidence. The agentic matrix adds a three-probe `MIT deck preview smoke` domain
for the command, output contract, and DMG smoke script. Current source-checkout
evidence passes `132/132` with `skipped=0` in
`/Users/idc2.0/Desktop/dogfood/garnet-agentic-dogfood-20260516-190902`, and
packaged app/DMG smoke passes in
`/Users/idc2.0/Desktop/dogfood/garnet-studio-dmg-smoke-20260516-190737` for DMG
SHA-256 `eb91e2d6525b7c71ff8c1066501e83bc889403af0fcc3e8b6a4bbc85becf8de6`.
This proves executable packaged-app deck-preview generation only; it is still
not human/aesthetic deck approval, notarization, Windows/Linux runtime proof,
provider-backed conversion, native backend lowering, mobile distribution, or
final acceptance.
Phase 6BI tightens that packaged-app smoke into manifest-verified deck-preview
evidence: `GarnetStudio --mit-deck-preview-smoke` now runs `shasum -a 256 -c
MANIFEST.sha256` inside the generated preview output directory and exits through
the deck-preview smoke failure path when a stale manifest is present. The
agentic matrix expands the `MIT deck preview smoke` domain to four probes by
checking the checksum-verification contract, and current source-checkout
evidence passes `133/133` with `skipped=0` in
`/Users/idc2.0/Desktop/dogfood/garnet-agentic-dogfood-20260516-192458`.
Packaged app/DMG smoke passes in
`/Users/idc2.0/Desktop/dogfood/garnet-studio-dmg-smoke-20260516-192532` for DMG
SHA-256 `ee6426be2e8ef9bc85de32dfc156297cc1662b51abd49bb74fccadfff2a2a12c`;
the nested `studio-deck-preview/MANIFEST.sha256` verifies the HTML, JSON, and
outline Markdown outputs. This remains unsigned/local packaged-app evidence,
not human/aesthetic deck approval, Developer ID notarization, Windows/Linux
runtime proof, provider-backed conversion, native backend lowering, mobile
distribution, production-ready language status, or final MIT/productization
acceptance.
Phase 6BJ makes that proof easier to audit from the Desktop bundle: the
mounted-DMG smoke now runs a separate
`copied-app-mit-deck-preview-manifest-verify` command after the copied app
generates the preview, preserves stdout/stderr logs for that nested checksum
verification, and records a checks-table row pointing directly at
`studio-deck-preview/MANIFEST.sha256`. The agentic matrix expands the `MIT deck
preview smoke` domain to five probes by checking that the dedicated DMG manifest
log remains wired. Current source-checkout evidence passes `134/134` with
`skipped=0` in
`/Users/idc2.0/Desktop/dogfood/garnet-agentic-dogfood-20260516-194315`.
Packaged app/DMG smoke passes in
`/Users/idc2.0/Desktop/dogfood/garnet-studio-dmg-smoke-20260516-194329` for DMG
SHA-256 `c277e20c90a7cf11bcbcba41eee9d63414c8c737c2ddf5040a26601a5f777ffb`;
the dedicated log shows all three nested preview files as `OK`. This remains
unsigned/local packaged-app evidence, not human/aesthetic deck approval,
Developer ID notarization, Windows/Linux runtime proof, provider-backed
conversion, native backend lowering, mobile distribution, production-ready
language status, or final MIT/productization acceptance.
Phase 6BK turns the deck-preview browser-smokeable claim into a real browser
proof surface. `scripts/smoke_garnet_mit_deck_preview_browser.mjs` generates the
deck-preview bundle, verifies its `MANIFEST.sha256`, serves it locally, opens it
in headless Chrome through CDP, captures a screenshot, and checks desktop plus
mobile layout for no horizontal overflow, no external assets, current `58.6%`
and `87/87` metrics, speaker notes, evidence sections, and forbidden-claim
boundary copy. The first live run caught desktop overflow in long evidence
paths; the deck CSS now wraps long `code`, `li`, `p`, and table-cell content.
Current source-checkout evidence passes `135/135` with `skipped=0` in
`/Users/idc2.0/Desktop/dogfood/garnet-agentic-dogfood-20260516-200458`.
Browser smoke evidence passes in
`/Users/idc2.0/Desktop/dogfood/garnet-mit-deck-preview-browser-smoke-20260516-201326`;
both the smoke bundle and nested deck-preview manifest verify. This remains
browser-layout evidence for a generated review artifact, not human/aesthetic
deck approval, Developer ID notarization, Windows/Linux runtime proof,
provider-backed conversion, native backend lowering, mobile distribution,
production-ready language status, or final MIT/productization acceptance.
Phase 6BL removes the Node 20-backed first-party GitHub Action warnings that
surfaced during the post-merge verification for PR #154. The workflows now pin
GitHub-hosted actions to Node 24-capable majors (`actions/checkout@v6`,
`actions/setup-python@v6`, `actions/cache@v5`, `actions/upload-artifact@v6`,
and `actions/download-artifact@v8`) while leaving non-GitHub actions unchanged.
`scripts/test_github_actions_node24_readiness.py` is wired into CI's agent
documentation contract job, and the agentic dogfood matrix adds a `CI action
runtime` probe so future regressions are caught before merge. The first source
matrix run preserved the expected stream-mismatch failure in
`/Users/idc2.0/Desktop/dogfood/garnet-agentic-dogfood-20260516-203128`; after
fixing the probe to check unittest stderr, current source-checkout evidence
passes `136/136` with `skipped=0` in
`/Users/idc2.0/Desktop/dogfood/garnet-agentic-dogfood-20260516-203908`.
This is CI runtime hardening only, not a new language/runtime capability or a
claim of final MIT/productization acceptance.

Phase 6BM makes the future provider-backed converter question more concrete
without enabling providers. `scripts/garnet_converter_llm_feasibility.py` now
emits a machine-readable Provider Option Registry for ten candidates: OpenAI
GPT-5.5 class models, Anthropic Claude Opus/Sonnet class models, xAI Grok code
models, Kimi/Moonshot Kimi K-series, Google Gemini/Gemma, DeepSeek coder models,
Qwen coder models, local 1.58-bit models, a domain-fine-tuned Garnet adapter,
and a multi-model reviewer quorum. Each option remains advisory-only,
disabled by default, source-omitted by default, privacy-review-gated, and
human-approval-gated; provider-backed conversion is still inactive. The
adoption and MIT-readiness reporters surface that registry explicitly, the public
landing/status pages name it as an evaluation contract, and the agentic matrix
adds a fifth `converter LLM feasibility` probe. Current source-checkout evidence
passes `137/137` with `skipped=0` in
`/Users/idc2.0/Desktop/dogfood/garnet-agentic-dogfood-20260516-210126`.
This is converter-advisory structure only, not provider-backed LLM conversion,
deterministic broad-language frontends, native backend lowering, production
readiness, or final MIT/productization acceptance.

Phase 6BN exposes that provider-option registry through Garnet Studio without
changing the trust boundary. The Converter panel now includes `Provider Options`,
which locates the source or packaged `garnet_converter_llm_feasibility.py`,
runs it with `--output-dir`, and preserves a manifested
`~/Desktop/dogfood/garnet-studio-provider-options-<stamp>` bundle while stating
that provider-backed conversion is not active. SwiftPM tests cover the locator,
runner, and Desktop evidence directory; the agentic matrix adds a three-probe
`converter provider options UX` domain. Current source-checkout evidence passes
`140/140` with `skipped=0` in
`/Users/idc2.0/Desktop/dogfood/garnet-agentic-dogfood-20260516-213339`.
The same slice also repaired packaged-resource coverage for the Node 24 checker,
MIT deck-preview browser smoke harness, and `.github/workflows` inputs after
packaged app matrix smoke exposed that they were source-checkout-only. Packaged
app evidence now passes in
`/Users/idc2.0/Desktop/dogfood/garnet-agentic-dogfood-20260516-213430`;
copied-DMG evidence passes in
`/Users/idc2.0/Desktop/dogfood/garnet-agentic-dogfood-20260516-213445`; and
the DMG smoke bundle verifies in
`/Users/idc2.0/Desktop/dogfood/garnet-studio-dmg-smoke-20260516-213444` for
DMG SHA-256
`0b6bd57e9737c9ab62b84ee858f1905396b4843f85be5a09ba917730ecd578e8`. This
is Studio evidence UX only, not a provider adapter, source upload path,
provider-backed conversion, broad deterministic frontend support, native
backend lowering, notarized distribution, or final MIT/productization
acceptance.

Phase 6BO closes the follow-on CodeQL action-runtime drift found by the
post-merge PR #157 checks. CodeQL passed, but GitHub annotated the workflow for
using `github/codeql-action/*@v3` on the deprecated Node 20 action runtime, so
the CodeQL workflow now pins `github/codeql-action/init@v4`,
`github/codeql-action/autobuild@v4`, and
`github/codeql-action/analyze@v4`. The Node 24 readiness regression test now
scans both first-party `actions/*` pins and CodeQL pins, and the agentic
dogfood matrix claim names both surfaces. Current source-checkout evidence
passes `140/140` with `skipped=0` in
`/Users/idc2.0/Desktop/dogfood/garnet-agentic-dogfood-20260516-215539`;
packaged app evidence passes in
`/Users/idc2.0/Desktop/dogfood/garnet-agentic-dogfood-20260516-215723`;
copied-DMG evidence passes in
`/Users/idc2.0/Desktop/dogfood/garnet-agentic-dogfood-20260516-215740`; and
the DMG smoke bundle verifies in
`/Users/idc2.0/Desktop/dogfood/garnet-studio-dmg-smoke-20260516-215739` for
DMG SHA-256
`93daca36ae5877560122fd21692ba451a6993803503267998b01a2e3b76d9fbd`. This is
CI runtime maintenance only, not a new language/runtime capability,
distribution-signing proof, or final MIT/productization acceptance.

Phase 6BP closes a small checker-surface gap in the same CI action-runtime
gate: `scripts/test_github_actions_node24_readiness.py` now scans both `.yml`
and `.yaml` workflow files. A new temp-workflow regression requires a `.yaml`
file with `actions/checkout@v5` to be rejected by the shared scanner; the
checker now extracts workflow discovery and action pin scanning into reusable
functions, and the agentic dogfood matrix expectation was updated to the
expanded three-test contract after the first strict matrix run preserved that
stale-output mismatch. Current source-checkout evidence
passes `140/140` with `skipped=0` in
`/Users/idc2.0/Desktop/dogfood/garnet-agentic-dogfood-20260516-221320`;
packaged app evidence passes in
`/Users/idc2.0/Desktop/dogfood/garnet-agentic-dogfood-20260516-221336`;
copied-DMG evidence passes in
`/Users/idc2.0/Desktop/dogfood/garnet-agentic-dogfood-20260516-221403`; and
the DMG smoke bundle verifies in
`/Users/idc2.0/Desktop/dogfood/garnet-studio-dmg-smoke-20260516-221402` for
DMG SHA-256
`eb853428fad50f91e6df4962f5c05437e05a58b6ea0a2b48af89cf934d4ec731`. This is
CI checker coverage only, not a new product or language capability.

Phase 6BR refreshes the repo-owned promo proof beat after the dogfood matrix
expanded to `142` source-checkout probes. A new regression derives the current
matrix inventory and requires `docs/promo/composition.html` to expose the same
`data-dogfood-probes` value and visible proof number; `scripts/garnet_promo_video_status.py`
now reports `dogfood_probe_count`, `declared_dogfood_probe_count`, and
`dogfood_probe_count_matches` inside the composition source contract. The
promo was rerendered from that source into
`/Users/idc2.0/Desktop/dogfood/garnet-promo-video`, passed automated visual QA
in `/Users/idc2.0/Desktop/dogfood/garnet-promo-video-visual-qa`, exported
website-ready assets in
`/Users/idc2.0/Desktop/dogfood/garnet-promo-video-website-export`, and synced
the public site assets with manifested evidence in
`/Users/idc2.0/Desktop/dogfood/garnet-promo-video-site-sync`. The promo lane
remains `public-site-embedded` at `95.0%`; human/aesthetic acceptance remains
open, and this is not a claim of final MIT/productization acceptance.

Phase 6BR makes the proof/benchmark/empirical lane falsifiable without
pretending it is complete. `scripts/garnet_proof_benchmark_status.py` now
inventories the three current Criterion harnesses (`garnet-parser` parse,
`garnet-interp` eval, and `garnet-memory` vector), the empirical validation
plan, the developer-comprehension protocol, and Paper VI notes while reporting
benchmark measurements, mechanized RustBelt/Iris/Coq proof, native backend
proof, and external study execution as unclaimed. The MIT objective and
Mac-continuation reporters consume that status, the packaged Studio resources
now include the reporter plus its minimal benchmark/protocol context, and the
agentic dogfood matrix adds a `proof benchmark empirics` probe. That expands
the source-checkout matrix inventory to `142` probes, so the promo composition
and rendered public-site assets were refreshed to expose `142` instead of
`140`. Local proof-status evidence verifies in
`/Users/idc2.0/Desktop/dogfood/garnet-proof-benchmark-status-20260516-2312`;
the promo render, visual QA, website export, and site sync bundles were
refreshed under their stable Desktop paths. This is a scaffold/inventory and
presentation-freshness pass only, not benchmark measurement, formal proof,
production native compiler proof, PLDI-grade empirical validation, human
aesthetic promo acceptance, or final MIT/productization acceptance.

Phase 6BS adds a compile-only benchmark verification slice for the same harnesses.
`scripts/garnet_benchmark_no_run.py` now emits manifest-checked evidence for
`cargo bench --no-run` on parser/interp/memory with strict no-claim boundaries:
command shape, return codes, stdout/stderr logs, environment metadata, and
`not-measured` status. The agentic matrix now includes a dedicated
`report-benchmark-no-run-status` probe that expects compile-verified overall
status when the commands run successfully.

Phase 6BT refreshes final Mac-side build evidence from the Apple M5 checkout at
`a238b20` without moving the MIT/productization percentage. The macOS Studio
package now stages `garnet_benchmark_no_run.py` and
`garnet_windows_linux_studio_status.py`, and copied-DMG matrix runs treat
source-workspace-only benchmark compile probes as explicit packaged-resource
skips when `Contents/Resources/Cargo.toml` is absent. Fresh evidence verifies
the rebuilt unsigned/ad-hoc Studio DMG in
`/Users/idc2.0/Desktop/dogfood/garnet-studio-dmg-smoke-20260518-182114`,
the notarization preflight blocker bundle in
`/Users/idc2.0/Desktop/dogfood/garnet-studio-notarization-preflight-20260518-182133`,
the web/PWA browser smoke in
`/Users/idc2.0/Desktop/dogfood/garnet-web-pwa-browser-smoke-20260518-182208`,
the deck-preview browser smoke in
`/Users/idc2.0/Desktop/dogfood/garnet-mit-deck-preview-browser-smoke-20260518-182149`,
the source-checkout strict dogfood matrix in
`/Users/idc2.0/Desktop/dogfood/garnet-agentic-dogfood-20260518-182651`,
and one real Apple M5 parser Criterion measurement bundle in
`/Users/idc2.0/Desktop/dogfood/garnet-m5-parser-benchmark-measurement-20260518-182310`.
That measurement is a scoped parser run only; it is not a full benchmark
campaign, native backend performance claim, mechanized proof, notarized macOS
distribution claim, or Windows/Linux runtime proof.

## Historical Material

Older milestone files are preserved because they explain how the project got
here. They are not automatically true of current `main`. Use
`F_Project_Management/GARNET_CURRENT_VS_HISTORICAL_LEDGER.md` to decide whether
a claim is current implementation truth, historical proof, roadmap, or archive.
