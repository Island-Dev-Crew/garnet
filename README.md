<p align="center">
  <img src="garnet-cli/assets/garnet-logo.png" alt="Garnet" width="120">
</p>

<h1 align="center">Garnet</h1>

<p align="center"><strong>Rust rigor. Ruby velocity. One coherent language —<br>
built for the code agents write and humans accept.</strong></p>

<p align="center"><em>No authority without evidence. Acceptance is a decision made on evidence your own toolchain recomputes.</em></p>

<p align="center">
  <a href="https://github.com/Island-Dev-Crew/garnet/releases/latest">Release <!-- truth:latest_tag -->v0.8.5<!-- /truth --> · GPG-signed checksums</a> ·
  <a href="#license">MIT OR Apache-2.0</a> ·
  <a href="https://garnet-lang.org">garnet-lang.org</a> ·
  <a href="https://garnet-lang.org/status.html">Verified today / Still open</a> ·
  <a href="C_Language_Specification/GARNET_v1_0_Mini_Spec.md">Mini-Spec v1.0</a> ·
  <a href="FAQ.md">FAQ</a>
</p>

<p align="center"><sub>Source on <code>main</code> is <!-- truth:version -->0.8.5<!-- /truth -->; the last release is <!-- truth:latest_tag -->v0.8.5<!-- /truth -->.</sub></p>

<p align="center"><sub>v0.8.3 ships the 24-row gate, <code>mem</code> and seal/v2 described below. The v0.8.2 binary gates 15 host primitives, has no <code>mem</code> capability gate and emits seal/v1.</sub></p>

---

## Why Garnet

Every ambitious team makes the same bargain: **Rust for the hot path, Ruby for the
orchestration, and a painful FFI between them** — or one language and its weakness swallowed
whole. Garnet refuses the bargain. Managed mode (`def` + ARC + exceptions) feels like Ruby.
Safe mode (`@safe fn` + ownership + `Result`) feels like Rust. The mode bridge is specified, not
yet wired; `garnet check` reports mode-boundary call sites. One grammar, two registers, no FFI
between them.

And in 2026 there's a second bargain nobody should accept. AI agents now write the code;
**human review is the bottleneck**, and signatures alone can't tell you what a change is
*allowed to do* — the supply chain has already produced validly-signed malware. Garnet doesn't
ask you to trust that the model understood. **It makes acceptance a decision on capability
evidence your own toolchain recomputes — not the model's claims**: functions declare their
authority budget, the checker verifies declared budgets transitively across the named call
edges it can build from annotated functions, cycles included, and `diff-caps` answers
*"what new authority does this change declare?"* in one screen.

## Origin

Garnet began with a question: if a machine writes the code, what must the human accepting it be able to verify? DHH supplied the spark in [DHH’s new way of writing code](https://newsletter.pragmaticengineer.com/p/dhhs-new-way-of-writing-code) on The Pragmatic Engineer, published April 8, 2026. The idea moved from thought to machine around March-April 2026.

The loop closed publicly on August 26, 2026, with Lex Fridman Podcast [#501 – DHH: Future of Programming, AI, Agentic Engineering, Vibe Coding & Linux](https://lexfridman.com/dhh-2/). Those two conversations bracket Garnet's origin: make authority visible to the person accepting agent-written code, then make the traps match the claim ([U-72](F_Project_Management/W_TRUST/AUGUST_2026_ARC_REGISTER_SWEEP_2026-08-27.md#u-72--origin-record-correction-the-spark-was-dhh-on-the-pragmatic-engineer)).

## Sixty seconds of Garnet

```garnet
# Managed mode — Ruby feel, zero ceremony
@caps(fs)
def load_config(path) {
  try {
    std::json::parse(fs::read_file(path))
  } rescue e {   # any fs/parse failure → nil (the checker nudges: name the type)
    nil
  }
}

# Safe mode — Rust rigor where it earns its keep
@safe
fn checksum(borrow data: String) -> String {
  crypto::blake3(data)   # BLAKE3, hex-encoded
}

# Agent-native: memory and actors are language, not libraries
actor Researcher {
  memory episodic events  : EpisodeStore<Event>
  memory semantic  facts  : VectorIndex<Fact>
  protocol recall(q: String) -> Array<Fact>
}

# And the checker holds the line — declared budget vs. actual use:
@caps(net)
def sneaky() {
  fs::read_file("/etc/passwd")
}
# $ garnet check
# caps coverage: function `sneaky` does not declare `fs`
# but transitively calls `fs::read_file` which requires it
```

## What no other language gives you

The pillars are individually precedented — Pony and Austral, Wasmtime and eBPF, Sigstore and
SLSA each do a piece well. **Garnet's bet is the integration**, enforced at the language layer
and aimed at agent-authored code:

- **`diff-caps`** — the capability-surface diff as an acceptance gate. When a dependency or an
  agent's PR changes what the code *can do*, you review the program-wide declared authority delta,
  not every line; a per-function gain inside that surface is shown for review, not failed.
  For individual changes, use `garnet diff-caps --machine --review old.garnet new.garnet`.
  The opt-in view reports gains, losses and removed annotations per function. A gain or a
  structural change can return 1 even when the program-wide union stays flat. The default
  verdict is unchanged. Use `garnet check --format trace file.garnet` for static diagnostics
  tied to the source bytes and `garnet caps --review-profile file.garnet` for the versioned
  declaration record. These views cannot grant permissions or approve changes.
- **`@caps(...)`** — functions declare their OS-authority budget; the CapCaps propagator checks
  declared budgets transitively at check time **across named call chains**, and the entry point
  must declare its budget. Reached instead through a function value, a closure, an actor handler,
  a top-level initializer, a string interpolation or `method_missing`, a call contributes no edge
  and the checker stays silent (finding U-91). A cycle in the call graph is followed: every function
  in it inherits the cycle's requirements (U-117, cured 2026-09). `garnet run` does not invoke the checker. Under the `garnet` CLI from v0.8.3
  (the v0.8.2 binary gates 15 and has no `mem` capability gate) the 24 gated host-authority primitives (fs, net, proc, env, time, log-to-file, and the four `memory::*`
  tiers under `mem`) additionally trap at run time
  unless the **program entry's** own declared budget covers the capability, whichever call edge
  reached them. The other 60 of the 84 registry rows carry no runtime gate, and they are not one group:
  58 require no capability at all (`std::uuid::new_v5` among them), and `net::tcp_listen` /
  `net::udp_bind` are unbridged and do not execute either. See the
  [capability enforcement scope table](C_Language_Specification/GARNET_CAPABILITY_ENFORCEMENT_SCOPE.md).
- **An enforced kernel** — `@caps` and `@max_depth` trap identically on both execution backends,
  with cross-OS trap parity recorded as evidence, not asserted.
- **The manifest** — `garnet build --deterministic --sign` emits a byte-identical manifest plus an
  Ed25519 signature; releases ship a CycloneDX SBOM and GPG-signed checksums.
- **Agent-native memory** — `memory working|episodic|semantic|procedural` as language keywords,
  so the runtime knows which kind it's allocating.
- **Actors** — in-process actors in the interpreter the CLI runs. `garnet check` rejects a
  protocol or handler that declares a `@nonsendable` payload type. Mailboxes hold 1024 messages
  unless `Actor.spawn(capacity)` sets another size, and a `tell` to a full mailbox fails. An actor
  promises nothing when it dies: no restart, no supervisor (ADR 0014). Ed25519-signed hot-reload
  with BLAKE3 schema fingerprints is in the separate Rust actor runtime (`garnet-actor-runtime`),
  a staging crate the `garnet` binary does not include (ADR 0015).

[GitHub's language bar](https://api.github.com/repos/Island-Dev-Crew/garnet/languages) counted this repository as **38.7% Python** at the 2026-08-31 `f6d3285` main snapshot because the trust and verification harness is Python; the product compiler and runtime are Rust.

## Install

```sh
curl --proto '=https' --tlsv1.2 -sSf https://garnet-lang.org/install.sh | sh
```

Release-first, source-fallback. <!-- truth:latest_tag -->v0.8.5<!-- /truth --> ships
`.deb` / `.rpm` packages and tarballs for Linux (x86_64, ARM64), macOS tarballs and a Windows
zip, with a GPG-signed `SHA256SUMS`; verify per [docs/release-signing.md](docs/release-signing.md).
The GPG signature covers `SHA256SUMS`, not the binaries.
The Linux assets need glibc 2.34+; CI installs them in clean Debian 12, Ubuntu 22.04 and AlmaLinux 9 containers.
On Windows, run `irm https://garnet-lang.org/install.ps1 | iex` in PowerShell. No matching
package for your platform? `install.sh` builds from source (Rust 1.95+; CI also tracks current stable — per
[CONTRIBUTING.md](CONTRIBUTING.md)), or:

```sh
git clone https://github.com/Island-Dev-Crew/garnet
cd garnet/garnet-cli && cargo install --path . --locked
```

## Quickstart

```sh
garnet new --template cli my_app    # also: web-api, agent-orchestrator
cd my_app
garnet test                         # starter tests pass green
garnet run src/main.garnet

# produce a reproducible, signed build:
garnet keygen my.key
garnet build --deterministic --sign my.key src/main.garnet
garnet verify src/main.garnet src/main.garnet.manifest.json --signature
```

## Verified today / Still open

Garnet is a **research-grade prototype (<!-- truth:latest_tag -->v0.8.5<!-- /truth -->), not
production-complete** — and this README will never tell you otherwise.

| Verified today | Still open |
|---|---|
| <!-- truth:latest_tag -->v0.8.5<!-- /truth --> release: Linux x86_64/ARM64 `.deb`, `.rpm` and tarballs, macOS tarballs, Windows zip, SBOM, GPG-signed `SHA256SUMS` | macOS `.pkg` notarization, Windows `.msi` (credential-gated) |
| `@caps` + `@max_depth` enforced on interpreter **and** VM; cross-OS trap parity recorded | OS-sandbox enforcement beyond Linux seccomp |
| Capability-bounded acceptance demo: agent code accepted *and refused* on evidence, sealed | **Under construction:** `garnet build --evidence` (W-SHIP; no shipping CLI flag); independent verification of the self-found red-team fix |
| <!-- truth:primitive_count -->84<!-- /truth --> capability- and stability-tagged stdlib primitives | Production VM performance (unbenchmarked, unclaimed) |
| LSP + VS Code extension (local VSIX), trivia-preserving CST, formatter baseline | Marketplace/OpenVSX publication; incremental parsing |
| Rust / Ruby / Python / Go migration assistant with lineage; output starts `@sandbox` + `@caps()` as reviewer notes | Package registry beyond stub |

The full ledger lives in [CURRENT_STATE.md](CURRENT_STATE.md); the readiness detail lives on
[the status page](https://garnet-lang.org/status.html). The evidence scorecard for the research
claims: 4 supported, 2 partial, 0 refuted, 1 pending-infra
([seven papers](A_Research_Papers/)). The measured results for experiments 2–6 cannot be reproduced from this repository: experiments 2, 4, 5 and 6 have no committed harness, and the experiment 3 harness does not include the measured run.

## Learn more

[Getting started](https://garnet-lang.org/getting-started.html) ·
[Mini-Spec v1.0](C_Language_Specification/GARNET_v1_0_Mini_Spec.md) ·
[Conformance matrix](C_Language_Specification/GARNET_v0_4_2_Conformance_Matrix.md) ·
[Capability model](FAQ.md#whats-the-capability-model) ·
[CRA Article 14 positioning](https://garnet-lang.org/cra-article-14.html) ·
[Script walkthroughs](F_Project_Management/GARNET_SCRIPT_WALKTHROUGHS.md) ·
[Research papers](A_Research_Papers/) ·
[Blog](https://garnet-lang.org/blog/)

## Community

Questions → [FAQ](FAQ.md), then [Discussions](https://github.com/Island-Dev-Crew/garnet/discussions) ·
Bugs → [Issues](https://github.com/Island-Dev-Crew/garnet/issues) ·
Security → [SECURITY.md](SECURITY.md) (private advisories, please) ·
Contributing → [CONTRIBUTING.md](CONTRIBUTING.md) + [Code of Conduct](CODE_OF_CONDUCT.md)

## License

Garnet is dual-licensed under either of

- the Apache License, Version 2.0 ([LICENSE-APACHE](LICENSE-APACHE)), or
- the MIT license ([LICENSE-MIT](LICENSE-MIT)),

at your option. Either is fine for commercial use.

Unless you explicitly state otherwise, any contribution intentionally submitted
for inclusion in the work by you, as defined in the Apache-2.0 license, shall be
dual licensed as above, without any additional terms or conditions.

---

<p align="center"><em>"Where there is no vision, the people perish." — Proverbs 29:18</em><br>
<sub>A project by Island Development Crew · Huntsville, AL</sub></p>
