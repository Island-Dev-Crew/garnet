//! Opt-in declaration review. The existing S37 gate remains independent.
//! Digests identify scanned bytes. Callers verify provenance separately.

use super::verify_gate::collect_targets_with_omissions;
use crate::{bound_source::read_bound_source, cap_manifest::file_label, edition_manifest};
use garnet_check::capability_surface::capability_functions;
use garnet_parser::{
    ast::{Annotation, TypeExpr},
    parse_source_with_edition,
};
use serde_json::{json, Value};
use std::collections::{BTreeMap, BTreeSet};
use std::path::Path;
use std::process::ExitCode;

type Caps = BTreeSet<String>;

struct Entry {
    owner: Option<String>,
    offset: usize,
    annotation: Option<usize>,
    caps: Caps,
}

struct Snapshot {
    // A path is data. A separator in it must never change the qualified symbol.
    entries: BTreeMap<(String, String), Entry>,
    aggregate: Caps,
    digest: Option<String>,
    sha256: BTreeMap<String, String>,
    directory: bool,
}

// Length prefixes make [a,bc] distinct from [ab,c].
fn frame(h: &mut blake3::Hasher, part: &str) {
    h.update(&(part.len() as u64).to_le_bytes());
    h.update(part.as_bytes());
}

fn snapshot(path: &Path) -> Result<Snapshot, String> {
    let directory = path.is_dir();
    if path.is_symlink() {
        return Err("supply a regular file or a directory directly".into());
    }
    let (targets, skipped) = collect_targets_with_omissions(path).map_err(|e| e.to_string())?;
    if skipped.total() != 0 {
        return Err(format!(
            "incomplete scan {:?}, compare clean source trees",
            skipped.by_rule()
        ));
    }
    if targets.is_empty() {
        return Err("no Garnet files".into());
    }

    let mut entries = BTreeMap::new();
    let mut aggregate = Caps::new();
    let mut sha256 = BTreeMap::new();
    let mut h = blake3::Hasher::new_derive_key("garnet.diff-caps.review/1 sources");
    h.update(&[u8::from(directory)]);
    // Use the UTF-8 relative path order on every platform.
    let mut files = BTreeMap::new();
    for target in targets {
        let label = if directory {
            file_label(path, &target)?
        } else {
            String::new()
        };
        if files.insert(label, target).is_some() {
            return Err("ambiguous file name".into());
        }
    }
    for (file, target) in files {
        if !target.is_file() || target.is_symlink() {
            return Err("expected a regular source file without symlinks".into());
        }
        let src = read_bound_source(&target).map_err(|e| e.to_string())?.text;
        sha256.insert(file.clone(), crate::bound_source::sha256(&src));
        let edition = edition_manifest::resolve_review_edition(&target)?;
        for part in [file.as_str(), edition.name(), src.as_str()] {
            frame(&mut h, part);
        }
        let module = parse_source_with_edition(&src, edition)
            .map_err(|e| format!("parse error in {}: {e}", target.display()))?;
        for (name, f, block) in capability_functions(&module) {
            // A legacy label omits trait arguments and does not distinguish
            // an impl from a same-named module. Refuse ambiguous pairing.
            let owner = match block {
                None => None,
                Some(block) => match &block.target {
                    TypeExpr::Named { path, args, .. }
                        if block.trait_ty.is_none()
                            && args.is_empty()
                            && block.type_params.is_empty() =>
                    {
                        Some(path.join("::"))
                    }
                    _ => return Err(format!("unsupported impl identity for {name}")),
                },
            };
            let mut item = Entry {
                owner,
                offset: f.span.start,
                annotation: None,
                caps: Caps::new(),
            };
            for attr in &f.annotations {
                if let Annotation::Caps(tags, span) = attr {
                    if item.annotation.replace(span.start).is_some() {
                        return Err(format!("multiple @caps on {name}"));
                    }
                    item.caps.extend(tags.iter().map(|c| c.as_str().to_owned()));
                }
            }
            aggregate.extend(item.caps.iter().cloned());
            if entries.insert((file.clone(), name), item).is_some() {
                return Err("ambiguous function label".into());
            }
        }
    }
    Ok(Snapshot {
        entries,
        aggregate,
        sha256,
        digest: Some(h.finalize().to_hex().to_string()),
        directory,
    })
}

/// Reuse the complete, identity-checked snapshot. No second scan or inference.
pub(super) fn declared_surface(path: &Path) -> Result<garnet_check::CapabilitySurface, String> {
    let state = snapshot(path)?;
    let mut named = BTreeMap::new();
    for ((file, name), entry) in state.entries {
        if entry.annotation.is_none() {
            continue;
        }
        if file.contains("::")
            || file.contains('\\')
            || file.split('/').any(|p| p.starts_with('.'))
            || file.chars().any(char::is_control)
        {
            return Err("ambiguous profile file label".into());
        }
        let identity = if state.directory {
            format!("{file}::{name}")
        } else {
            name
        };
        if named
            .insert(identity, entry.caps.into_iter().collect())
            .is_some()
        {
            return Err("ambiguous profile name".into());
        }
    }
    Ok(garnet_check::CapabilitySurface {
        has_wildcard: state.aggregate.contains("*"),
        aggregate: state.aggregate.into_iter().collect(),
        per_function: named.into_iter().collect(),
    })
}

fn offset(entry: &Entry) -> (usize, Option<usize>) {
    (entry.offset, entry.annotation)
}

fn compare(a: Snapshot, b: Snapshot) -> Result<(Value, u8), String> {
    if a.directory != b.directory {
        return Err("compare two files or two directories".into());
    }
    // A relative declaration gain matters even if another function already
    // names that permission. Removing an entire annotation is not narrowing.
    let mut changes = Vec::new();
    // A source file can contain only initialization or memory declarations.
    // Membership is independent of its functions and never changes the legacy gate.
    let mut file_changes = Vec::new();
    for file in a
        .sha256
        .keys()
        .chain(b.sha256.keys())
        .collect::<BTreeSet<_>>()
    {
        let kind = match (a.sha256.contains_key(file), b.sha256.contains_key(file)) {
            (false, true) => "file_added",
            (true, false) => "file_removed",
            _ => continue,
        };
        file_changes.push(json!({"file":file,"kind":kind}));
    }
    let mut status = u8::from(!file_changes.is_empty());
    let empty = Caps::new();
    for key in a
        .entries
        .keys()
        .chain(b.entries.keys())
        .collect::<BTreeSet<_>>()
    {
        let before = a.entries.get(key);
        let after = b.entries.get(key);
        let kind = match (before, after) {
            (Some(l), Some(r)) if l.owner != r.owner => {
                return Err(format!("ambiguous owner for {}", key.1))
            }
            (Some(l), Some(r)) if l.annotation.is_none() && r.annotation.is_some() => {
                "annotation_added"
            }
            (Some(l), Some(r)) if l.annotation.is_some() && r.annotation.is_none() => {
                "annotation_removed"
            }
            (Some(l), Some(r)) if l.caps != r.caps => "caps_changed",
            (None, Some(_)) => "function_added",
            (Some(_), None) => "function_removed",
            _ => continue,
        };
        let old = before.map_or(&empty, |d| &d.caps);
        let new = after.map_or(&empty, |d| &d.caps);
        let gained: Vec<_> = new.difference(old).collect();
        if kind != "caps_changed" || !gained.is_empty() {
            status = 1;
        }
        changes.push(json!({
            "file": key.0, "name": key.1, "kind": kind,
            "at": [before.map(offset), after.map(offset)],
            "gained": gained, "lost": old.difference(new).collect::<Vec<_>>(),
        }));
    }
    Ok((
        json!({
            "schema": "garnet.diff-caps.review/1",
            "scope": "declarations",
            "approval": false,
            "files_sha256":[a.sha256,b.sha256],
            "file_changes":file_changes,
            "sources_blake3": [a.digest, b.digest],
            "exit_code": status,
            "gained": b.aggregate.difference(&a.aggregate).collect::<Vec<_>>(),
            "lost": a.aggregate.difference(&b.aggregate).collect::<Vec<_>>(),
            "changes": changes
        }),
        status,
    ))
}

fn review(args: &[String]) -> Result<(Value, u8), String> {
    const USAGE: &str =
        "usage: garnet diff-caps --machine --review (OLD NEW | --added FILE | --removed FILE)";
    let mut side = None;
    let mut machine = false;
    let mut review = false;
    let mut paths = Vec::new();
    for arg in args {
        match arg.as_str() {
            "--machine" if !machine => machine = true,
            "--review" if !review => review = true,
            "--added" | "--removed" if side.is_none() => side = Some(arg.as_str()),
            _ if arg.starts_with("--") => return Err(USAGE.into()),
            _ => paths.push(Path::new(arg)),
        }
    }
    if !machine || !review {
        return Err(USAGE.into());
    }
    match (paths.as_slice(), side) {
        // File absence has no digest. Never substitute empty source text.
        ([file], Some(direction)) => {
            let meta = file
                .symlink_metadata()
                .map_err(|e| format!("{direction} {}: {e}", file.display()))?;
            if !meta.is_file() {
                return Err(format!(
                    "{direction} {}: expected a regular source file without links",
                    file.display()
                ));
            }
            let one = snapshot(file)?;
            let absent = Snapshot {
                aggregate: Caps::new(),
                entries: BTreeMap::new(),
                digest: None,
                sha256: BTreeMap::new(),
                directory: false,
            };
            if direction == "--added" {
                compare(absent, one)
            } else {
                compare(one, absent)
            }
        }
        ([old, new], None) => {
            let a = snapshot(old).map_err(|e| format!("old: {e}"))?;
            let b = snapshot(new).map_err(|e| format!("new: {e}"))?;
            compare(a, b)
        }
        _ => Err(USAGE.into()),
    }
}

pub fn run(args: &[String]) -> ExitCode {
    match review(args) {
        Err(err) => {
            eprintln!("garnet diff-caps: review unknown: {err}");
            ExitCode::from(2)
        }
        Ok((report, code)) => {
            println!("{report}");
            ExitCode::from(code)
        }
    }
}
