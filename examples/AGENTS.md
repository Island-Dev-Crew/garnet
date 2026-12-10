# AGENTS.md — Examples Contract

## Scope

Owns public Garnet examples and MVP demonstration programs.

## Stable Contracts

- Examples should teach one clear concept each.
- Do not let examples claim production readiness beyond the current README/FAQ status.
- Novel agentic examples should show memory/actor/capability concepts explicitly rather than hiding them behind comments.
- Keep examples synchronized with parser/interpreter/checker behavior.
- Idiomatic examples under `examples/idiomatic/` must pass `garnet check` with `0 diagnostics` and produce identical output on `garnet run` (`--interp`) and `garnet run --vm`; curated entries are enforced by `scripts/garnet_idiomatic_corpus.py` (trust-kernel wiring may follow an external Fast-Lane example PR).

## Required Checks

Run relevant parser, interpreter, or CLI tests after changing examples. For runnable examples, prefer `garnet run`, `garnet run --vm`, and `garnet check` smoke tests, and run `python3 -I scripts/test_garnet_idiomatic_corpus.py` when changing `examples/idiomatic/`.
