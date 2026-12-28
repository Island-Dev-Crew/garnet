//! Per-subcommand command implementations.
//!
//! Each submodule exports `pub fn run(...) -> ExitCode` that the
//! `garnet` binary dispatches to from `src/bin/garnet.rs`. Splitting
//! by command keeps any one file readable and makes the dispatch
//! table in `bin/garnet.rs` a thin pattern match.
//!
//! Helpers below are `pub(crate)` and shared across multiple
//! commands (episode logging, knowledge / strategy persistence,
//! AST item summaries).

pub mod add;
pub mod agent_loop;
pub mod bounds;
pub mod build;
pub mod caps;
pub mod caps_log;
pub mod ceilings;
pub mod check;
pub mod check_trace;
pub mod concurrency;
pub mod convert;
pub mod diff_caps;
pub mod diff_caps_review;
pub mod doc;
pub mod doctest;
pub mod eval;
pub mod fmt;
pub mod keygen;
pub mod mcp_caps;
pub mod mcp_serve;
pub mod new;
pub mod parse;
pub mod repl;
pub mod run;
pub mod sandbox;
pub mod seal;
pub mod test;
pub mod trust_report;
pub mod verify;
pub mod verify_gate;

use crate::cache::{self, Episode};
use crate::{knowledge, machine_key, provenance, strategies};
use std::path::Path;
use std::time::{Instant, SystemTime, UNIX_EPOCH};

/// Helper used by every subcommand at start: surface a one-line note for any
/// prior failures of the same source hash, and consult any strategies
/// matched by AST fingerprint similarity. Silent if nothing relevant.
pub(crate) fn surface_prior(source: &str) {
    let hash = cache::source_hash(source);
    let prior = cache::recall_audit(&hash);
    if prior.skipped > 0 {
        eprintln!(
            "note: ignored {} untrusted cache record(s) in .garnet-cache/episodes.log",
            prior.skipped
        );
    }
    let failures = prior.episodes.iter().filter(|e| e.outcome != "ok").count();
    if failures > 0 {
        eprintln!(
            "note: this source has {failures} prior failure(s) recorded in .garnet-cache/episodes.log"
        );
    }
    // Try to surface relevant strategies — best-effort, never fail.
    if let Ok(module) = garnet_parser::parse_source(source) {
        let target = knowledge::fingerprint(&module);
        let cwd = std::env::current_dir().unwrap_or_else(|_| std::path::PathBuf::from("."));
        if let Ok(conn) = strategies::open(&cwd) {
            let key = machine_key::machine_key();
            if let Ok(matches) = strategies::consult_with_audit(&conn, &target, 16, key) {
                if matches.skipped > 0 {
                    eprintln!(
                        "note: ignored {} untrusted strategy record(s) in .garnet-cache/strategies.db",
                        matches.skipped
                    );
                }
                let mut printed = 0;
                let mut quarantined = 0;
                for (dist, s) in matches.strategies.iter().filter(|(d, _)| *d <= 32) {
                    if provenance::verify_strategy(s, &cwd, key).is_err() {
                        quarantined += 1;
                        continue;
                    }
                    eprintln!(
                        "note: strategy '{}' applies (Hamming distance {dist}/256, last triggered ts={})",
                        s.heuristic, s.created_ts
                    );
                    printed += 1;
                    if printed == 3 {
                        break;
                    }
                }
                if quarantined > 0 {
                    eprintln!(
                        "note: quarantined {} untrusted strategy record(s) in .garnet-cache/strategies.db",
                        quarantined
                    );
                }
            }
        }
    }
}

/// Persist a knowledge-graph row + (optionally) synthesize new strategies.
/// Best-effort; failures are silent so they never break the CLI.
pub(crate) fn persist_knowledge(source: &str, source_hash: &str, outcome: &str) {
    let cwd = std::env::current_dir().unwrap_or_else(|_| std::path::PathBuf::from("."));
    let Ok(module) = garnet_parser::parse_source(source) else {
        return;
    };
    let fp = knowledge::fingerprint(&module);
    let ts = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_secs() as i64)
        .unwrap_or(0);
    if let Ok(conn) = knowledge::open(&cwd) {
        let _ = knowledge::record_context(&conn, source_hash, &fp, outcome, ts);
    }
    // Synthesize strategies from the cumulative episode log.
    if let Ok(strat_conn) = strategies::open(&cwd) {
        let cache_dir = cache::cache_dir_for(&cwd);
        let indexed = cache::read_all_indexed_in(&cache_dir);
        let episodes: Vec<_> = indexed.iter().map(|(_, ep)| ep.clone()).collect();
        let id_lookup: std::collections::HashMap<*const Episode, i64> = episodes
            .iter()
            .zip(indexed.iter().map(|(idx, _)| *idx))
            .map(|(ep, idx)| (ep as *const Episode, idx))
            .collect();
        let proposed = strategies::synthesize_from_episodes_with_ids(
            &episodes,
            |hash| {
                // Only recover the fingerprint if we just observed this hash.
                if hash == source_hash {
                    Some(fp)
                } else {
                    None
                }
            },
            |ep| id_lookup.get(&(ep as *const Episode)).copied(),
        );
        for s in proposed {
            let _ = strategies::record_strategy(&strat_conn, &s, ts);
        }
    }
}

/// Helper used by every subcommand at exit: append an episode record AND
/// fold the outcome into the SQLite knowledge + strategies stores.
pub(crate) fn record(
    cmd: &str,
    file: &str,
    source: &str,
    outcome: &str,
    error_kind: Option<String>,
    started: Instant,
    exit_code: i32,
) {
    let duration_ms = started.elapsed().as_millis() as u64;
    let hash = cache::source_hash(source);
    let ep = Episode::now(
        cmd,
        file,
        hash.clone(),
        outcome,
        error_kind,
        duration_ms,
        exit_code,
    );
    let _ = cache::record_episode(&ep);
    persist_knowledge(source, &hash, outcome);
}

/// Privacy-preserving label for cache episode records.
///
/// Episode logs can be copied accidentally even though generated projects
/// ignore `.garnet-cache/`. Keep useful project-local context without writing
/// absolute user, temp, or CI workspace paths into the cache.
pub(crate) fn cache_file_label(path: &Path) -> String {
    if !path.is_absolute() {
        return stable_path_label(path);
    }

    if let Ok(cwd) = std::env::current_dir() {
        if let Ok(rel) = path.strip_prefix(&cwd) {
            if !rel.as_os_str().is_empty() {
                return stable_path_label(rel);
            }
        }
        if let (Ok(cwd), Ok(path)) = (cwd.canonicalize(), path.canonicalize()) {
            if let Ok(rel) = path.strip_prefix(&cwd) {
                if !rel.as_os_str().is_empty() {
                    return stable_path_label(rel);
                }
            }
        }
    }

    match path.file_name().and_then(|name| name.to_str()) {
        Some(name) if !name.is_empty() => format!("<external>/{name}"),
        _ => "<external>".to_string(),
    }
}

fn stable_path_label(path: &Path) -> String {
    let parts: Vec<String> = path
        .components()
        .map(|component| component.as_os_str().to_string_lossy().into_owned())
        .filter(|part| !part.is_empty())
        .collect();

    if parts.is_empty() {
        ".".to_string()
    } else {
        parts.join("/")
    }
}

/// One-line description of an AST `Item` — used by `garnet parse` for
/// the structural summary and by other diagnostics that need a short
/// human-readable item label.
pub(crate) fn describe_item(item: &garnet_parser::ast::Item) -> String {
    use garnet_parser::ast::Item;
    match item {
        Item::Fn(f) => format!("fn/def {} ({} args)", f.name, f.params.len()),
        Item::Struct(s) => format!("struct {}", s.name),
        Item::Enum(e) => format!("enum {}", e.name),
        Item::Trait(t) => format!("trait {}", t.name),
        Item::Protocol(p) => format!("protocol {}", p.name),
        Item::Impl(_) => "impl block".to_string(),
        Item::Actor(a) => format!("actor {} ({} items)", a.name, a.items.len()),
        Item::Memory(m) => format!("memory {:?} {}", m.kind, m.name),
        Item::Module(m) => format!("module {}", m.name),
        Item::Use(u) => format!("use {}", u.path.join("::")),
        Item::Const(c) => format!("const {}", c.name),
        Item::Let(l) => format!("let {}", l.name),
    }
}
