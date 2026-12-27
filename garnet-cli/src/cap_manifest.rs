//! S36 — the capability manifest.
//!
//! A per-program / per-package artifact derived from S35's
//! [`garnet_check::CapabilitySurface`], serialized as **deterministic JSON**
//! (no `serde`, per the `manifest.rs` determinism stance; reusing
//! `crate::diagnostics::json_escape`). This is the artifact S37 `diff-caps`
//! compares across revisions and S38 `seal` embeds. It is distinct from the
//! build [`crate::manifest::Manifest`], which carries source/AST hashes but no
//! capability surface.

use crate::cmd::verify_gate::{collect_targets, collect_targets_with_omissions, ScanOmissions};
use crate::diagnostics::json_escape;
use crate::{edition_manifest, read_file};
use garnet_check::{capability_surface, CapabilitySurface};
use std::collections::BTreeSet;
use std::path::{Path, PathBuf};

/// Schema identifier baked into every capability manifest. Bump when the shape
/// changes; older consumers reject manifests they do not recognize.
pub const SCHEMA: &str = "garnet-capability-manifest-v1";

/// Language-neutral draft profile seeded by S98 for RFC-0001. This does not
/// replace Garnet's S36 schema; it is an export/profile that other toolchains
/// can implement against while the standard remains a draft.
pub const STANDARD_SCHEMA: &str = "capability-manifest/v1";

/// The declared capability surface of a program or package, as a versioned
/// manifest.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct CapabilityManifest {
    pub schema: String,
    pub surface: CapabilitySurface,
}

impl CapabilityManifest {
    /// Wrap a [`CapabilitySurface`] in a schema-versioned manifest.
    pub fn from_surface(surface: CapabilitySurface) -> Self {
        CapabilityManifest {
            schema: SCHEMA.to_string(),
            surface,
        }
    }

    /// Deterministic JSON: `{schema, aggregate, functions:[{name,caps}], wildcard}`.
    /// Field order is fixed; the surface is already sorted + deduplicated (S35).
    pub fn to_json(&self) -> String {
        let aggregate = json_str_array(&self.surface.aggregate);
        let functions = self
            .surface
            .per_function
            .iter()
            .map(|(name, caps)| {
                format!(
                    "{{\"name\":\"{}\",\"caps\":{}}}",
                    json_escape(name),
                    json_str_array(caps)
                )
            })
            .collect::<Vec<_>>()
            .join(",");
        format!(
            "{{\"schema\":\"{}\",\"aggregate\":{},\"functions\":[{}],\"wildcard\":{}}}",
            json_escape(&self.schema),
            aggregate,
            functions,
            self.surface.has_wildcard
        )
    }

    /// Deterministic language-neutral draft profile for RFC-0001.
    ///
    /// The profile intentionally exports only the declared capability surface
    /// available today. `source_span` is `null` until the CST/span migration can
    /// provide stable source coordinates without inventing precision.
    pub fn to_standard_profile_json(&self) -> String {
        let aggregate = json_str_array(&self.surface.aggregate);
        let entries = self
            .surface
            .per_function
            .iter()
            .map(|(name, caps)| {
                format!(
                    "{{\"kind\":\"function\",\"name\":\"{}\",\"capabilities\":{},\"source_span\":null}}",
                    json_escape(name),
                    json_str_array(caps)
                )
            })
            .collect::<Vec<_>>()
            .join(",");
        let limitations = json_str_array(&[
            "declared-surface only; does not prove absence of undeclared authority".to_string(),
            "draft/reference seed; no OWASP/LF adoption claimed".to_string(),
        ]);
        format!(
            "{{\"schema\":\"{}\",\"status\":\"draft-reference-seed\",\
             \"producer\":{{\"name\":\"garnet\",\"manifest_schema\":\"{}\"}},\
             \"surface\":{{\"aggregate\":{},\"entries\":[{}],\"wildcard\":{}}},\
             \"limitations\":{}}}",
            json_escape(STANDARD_SCHEMA),
            json_escape(&self.schema),
            aggregate,
            entries,
            self.surface.has_wildcard,
            limitations
        )
    }
}

/// Merge per-program surfaces into a single package surface: union aggregate,
/// every function entry sorted stably by name, OR-ed wildcard.
///
/// T5a (Codex round 2): entries are not deduplicated or sorted by their caps.
/// A repeated name keeps its multiplicity and declaration order, because the
/// last definition is the one that runs and `diff-caps` compares in order.
pub fn merge_surfaces(surfaces: Vec<CapabilitySurface>) -> CapabilitySurface {
    let mut aggregate: BTreeSet<String> = BTreeSet::new();
    let mut per_function: Vec<(String, Vec<String>)> = Vec::new();
    let mut has_wildcard = false;
    for surface in surfaces {
        aggregate.extend(surface.aggregate);
        per_function.extend(surface.per_function);
        has_wildcard |= surface.has_wildcard;
    }
    per_function.sort_by(|a, b| a.0.cmp(&b.0));
    CapabilitySurface {
        aggregate: aggregate.into_iter().collect(),
        per_function,
        has_wildcard,
    }
}

/// Build the merged capability surface for a path — a `.garnet` file or every
/// `.garnet` under a directory — edition-aware (S32). The shared entry used by
/// `garnet caps`, `garnet diff-caps`, and `garnet verify --caps-baseline`.
/// Returns a usage / parse / IO error message on failure.
pub fn surface_for_path(path: &Path) -> Result<CapabilitySurface, String> {
    let targets = collect_targets(path).map_err(|e| e.to_string())?;
    surface_from_targets(path, &targets)
}

/// [`surface_for_path`] plus the tally of directories the walk refused to read.
///
/// Crown C B-1: a caller that GATES on this surface should disclose the tally;
/// today `diff-caps` does and `caps` / `verify` / `sandbox-policy` do not. A
/// `.garnet` file under a skipped directory declares authority that is simply
/// unread — which is not the same claim as the diff-caps `scope` string, and
/// is not covered by it: `scope` disclaims *undeclared* authority.
pub fn surface_for_path_with_omissions(
    path: &Path,
) -> Result<(CapabilitySurface, ScanOmissions), String> {
    let (targets, omissions) = collect_targets_with_omissions(path).map_err(|e| e.to_string())?;
    Ok((surface_from_targets(path, &targets)?, omissions))
}

/// The capability surface of an already-collected target list. Both public
/// entry points walk through the one shared collector in `verify_gate`
/// (`collect_targets` is `collect_targets_with_omissions` without the tally)
/// and hand the result here, so they cannot diverge on what they read.
fn surface_from_targets(path: &Path, targets: &[PathBuf]) -> Result<CapabilitySurface, String> {
    if targets.is_empty() {
        return Err(format!("no .garnet files found under {}", path.display()));
    }
    // T5a (C1-01): in directory mode every function is named by its file, so
    // same-named functions in two files are not collapsed into one entry.
    let qualify_by_file = path.is_dir();
    let mut surfaces = Vec::with_capacity(targets.len());
    for target in targets {
        let src = read_file(target)?;
        let resolved = edition_manifest::resolve_edition_for(target)?;
        if let Some(warning) = resolved.warning {
            eprintln!("{warning}");
        }
        let edition = resolved.edition;
        let module = garnet_parser::parse_source_with_edition(&src, edition)
            .map_err(|e| format!("parse error in {}: {e}", target.display()))?;
        let surface = capability_surface(&module);
        surfaces.push(if qualify_by_file {
            file_qualified(surface, &file_label(path, target)?)
        } else {
            surface
        });
    }
    if surfaces.len() == 1 {
        #[allow(clippy::expect_used)]
        // INVARIANT: guarded by the len() == 1 check on the previous line —
        // pop() on a one-element Vec cannot return None.
        let only = surfaces.pop().expect("one surface");
        return Ok(only);
    }
    Ok(merge_surfaces(surfaces))
}

/// The label a directory-mode surface gives one file: its path relative to the
/// scanned directory, with `/` separators on every OS and the `.garnet` suffix
/// kept, so a file label can never be mistaken for a module path.
///
/// A path that is not valid UTF-8 is an error, not a lossy label: two such
/// files could otherwise share one label and merge their functions' names.
pub(crate) fn file_label(root: &Path, target: &Path) -> Result<String, String> {
    let rel = target.strip_prefix(root).unwrap_or(target);
    rel.components()
        .map(|c| {
            c.as_os_str().to_str().map(str::to_owned).ok_or_else(|| {
                format!(
                    "{}: path is not valid UTF-8, so it cannot be named in a capability surface",
                    target.display()
                )
            })
        })
        .collect::<Result<Vec<_>, _>>()
        .map(|parts| parts.join("/"))
}

/// A copy of `surface` whose per-function names are prefixed `<label>::`.
fn file_qualified(surface: CapabilitySurface, label: &str) -> CapabilitySurface {
    let mut per_function: Vec<(String, Vec<String>)> = surface
        .per_function
        .into_iter()
        .map(|(name, caps)| (format!("{label}::{name}"), caps))
        .collect();
    per_function.sort_by(|a, b| a.0.cmp(&b.0));
    CapabilitySurface {
        per_function,
        ..surface
    }
}

/// Render a slice of strings as a JSON array of escaped strings.
pub(crate) fn json_str_array(items: &[String]) -> String {
    let inner = items
        .iter()
        .map(|s| format!("\"{}\"", json_escape(s)))
        .collect::<Vec<_>>()
        .join(",");
    format!("[{inner}]")
}

#[cfg(test)]
mod tests {
    use super::*;

    fn surface(
        aggregate: &[&str],
        per_fn: &[(&str, &[&str])],
        wildcard: bool,
    ) -> CapabilitySurface {
        CapabilitySurface {
            aggregate: aggregate.iter().map(|s| s.to_string()).collect(),
            per_function: per_fn
                .iter()
                .map(|(n, caps)| (n.to_string(), caps.iter().map(|c| c.to_string()).collect()))
                .collect(),
            has_wildcard: wildcard,
        }
    }

    #[test]
    fn manifest_json_shape_and_schema() {
        let m = CapabilityManifest::from_surface(surface(
            &["fs", "net"],
            &[("main", &[]), ("reader", &["fs"])],
            false,
        ));
        let json = m.to_json();
        assert!(json.contains(r#""schema":"garnet-capability-manifest-v1""#));
        assert!(json.contains(r#""aggregate":["fs","net"]"#), "{json}");
        assert!(json.contains(r#"{"name":"main","caps":[]}"#), "{json}");
        assert!(
            json.contains(r#"{"name":"reader","caps":["fs"]}"#),
            "{json}"
        );
        assert!(json.contains(r#""wildcard":false"#));
    }

    #[test]
    fn manifest_json_is_deterministic() {
        let m = CapabilityManifest::from_surface(surface(&["net", "fs"], &[("a", &["fs"])], true));
        assert_eq!(m.to_json(), m.to_json());
        assert!(m.to_json().contains(r#""wildcard":true"#));
    }

    #[test]
    fn merge_unions_and_keeps_every_entry_in_order() {
        // T5a (Codex round 2): merging no longer dedups (name, caps) entries.
        // A repeated name's entries keep their multiplicity and declaration
        // order, because the last definition is the one that runs.
        let merged = merge_surfaces(vec![
            surface(&["fs"], &[("a", &["fs"])], false),
            surface(&["net"], &[("b", &["net"])], true),
            surface(&["fs"], &[("a", &["fs"])], false),
        ]);
        assert_eq!(merged.aggregate, vec!["fs", "net"]);
        let names: Vec<&str> = merged
            .per_function
            .iter()
            .map(|(n, _)| n.as_str())
            .collect();
        assert_eq!(names, vec!["a", "a", "b"]);
        assert!(merged.has_wildcard);
    }

    #[test]
    fn merge_keeps_a_repeated_name_in_declaration_order() {
        let merged = merge_surfaces(vec![
            surface(
                &["fs"],
                &[("a.garnet::f", &["fs"]), ("a.garnet::f", &[])],
                false,
            ),
            surface(&[], &[("b.garnet::g", &[])], false),
        ]);
        let entries: Vec<(&str, usize)> = merged
            .per_function
            .iter()
            .map(|(n, c)| (n.as_str(), c.len()))
            .collect();
        assert_eq!(
            entries,
            vec![("a.garnet::f", 1), ("a.garnet::f", 0), ("b.garnet::g", 0)]
        );
    }

    #[test]
    fn file_label_uses_forward_slashes_and_keeps_the_suffix() {
        let root = Path::new("pkg");
        assert_eq!(
            file_label(root, &root.join("a.garnet")).as_deref(),
            Ok("a.garnet")
        );
        assert_eq!(
            file_label(root, &root.join("lib").join("b.garnet")).as_deref(),
            Ok("lib/b.garnet")
        );
    }

    #[cfg(unix)]
    #[test]
    fn file_label_rejects_a_non_utf8_path_instead_of_collapsing_it() {
        // T5a (Codex review of #598): a lossy conversion maps a\x80.garnet and
        // a\x81.garnet to one label, so two files' functions share names.
        use std::ffi::OsStr;
        use std::os::unix::ffi::OsStrExt;
        let root = Path::new("pkg");
        for bytes in [&b"pkg/a\x80.garnet"[..], &b"pkg/a\x81.garnet"[..]] {
            let target = Path::new(OsStr::from_bytes(bytes));
            assert!(file_label(root, target).is_err(), "{target:?}");
        }
    }

    #[test]
    fn file_qualified_prefixes_every_name_and_keeps_the_rest() {
        let q = file_qualified(
            surface(&["fs"], &[("m::f", &["fs"]), ("main", &[])], true),
            "a.garnet",
        );
        let names: Vec<&str> = q.per_function.iter().map(|(n, _)| n.as_str()).collect();
        assert_eq!(names, vec!["a.garnet::m::f", "a.garnet::main"]);
        assert_eq!(q.aggregate, vec!["fs"]);
        assert!(q.has_wildcard);
    }

    #[test]
    fn json_escapes_unusual_cap_names() {
        // A user-defined Capability::Other could carry odd characters.
        let m = CapabilityManifest::from_surface(surface(&["wei\"rd"], &[], false));
        assert!(m.to_json().contains(r#"\"rd"#), "{}", m.to_json());
    }

    #[test]
    fn standard_profile_keeps_draft_scope_and_declared_surface() {
        let m = CapabilityManifest::from_surface(surface(&["fs"], &[("main", &["fs"])], false));
        let json = m.to_standard_profile_json();
        assert!(json.contains(r#""schema":"capability-manifest/v1""#));
        assert!(json.contains(r#""status":"draft-reference-seed""#));
        assert!(json.contains(r#""manifest_schema":"garnet-capability-manifest-v1""#));
        assert!(json.contains(r#""source_span":null"#));
        assert!(json.contains("does not prove absence of undeclared authority"));
    }
}
