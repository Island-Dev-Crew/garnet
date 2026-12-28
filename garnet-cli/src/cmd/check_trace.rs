//! Source-bound static diagnostics. No execution, cache, edits or grants.
use crate::diagnostics::{from_parse_error, Severity};
use garnet_check::{
    caps_graph::{CapsRoute, CapsTrace},
    CheckError,
};
use garnet_parser::{ast::Module, token::Span};
use serde_json::{json, Value};
use std::{path::Path, process::ExitCode};

pub fn run(args: &[String]) -> ExitCode {
    let file = match args {
        [flag, value, file]
            if flag == "--format" && value == "trace" && !file.starts_with("--") =>
        {
            file
        }
        [file, flag, value]
            if flag == "--format" && value == "trace" && !file.starts_with("--") =>
        {
            file
        }
        _ => {
            eprintln!("usage: garnet check --format trace FILE");
            return ExitCode::from(2);
        }
    };
    let path = Path::new(file);
    if !path.is_file() || path.is_symlink() {
        eprintln!("garnet check: failed to read {file}, expected regular source");
        return ExitCode::from(2);
    }
    let src = match crate::bound_source::read_bound_source(path) {
        Ok(input) => input.text,
        Err(error) => {
            eprintln!("garnet check: failed to read {file}: {error}");
            return ExitCode::from(2);
        }
    };
    let (exit, diagnostics) = analyze(path, &src);
    let doc = json!({
        "schema": "garnet.trace/1","lane":"production",
        "source_sha256":crate::bound_source::sha256(&src),
        "source_blake3": blake3::hash(src.as_bytes()).to_string(),
        "approval": false,
        "exit": exit,
        "diagnostics": diagnostics,
    });
    println!("{doc}");
    ExitCode::from(exit)
}

fn analyze(path: &Path, src: &str) -> (u8, Vec<Value>) {
    let edition = match crate::edition_manifest::resolve_review_edition(path) {
        Ok(resolved) => resolved,
        Err(message) => {
            return (
                2,
                vec![json!({
                    "code":"manifest.bad_edition", "severity":"error", "message":message, "range":null
                })],
            );
        }
    };
    let positions = Positions::new(src);
    match garnet_parser::parse_source_with_edition(src, edition) {
        Ok(module) => check(&module, &positions),
        Err(err) => {
            let diag = from_parse_error(&err);
            (
                2,
                vec![json!({
                    "code":diag.code, "severity":diag.severity.wire(),
                    "message":diag.message, "range":positions.range(err.span())
                })],
            )
        }
    }
}

fn check(module: &Module, positions: &Positions<'_>) -> (u8, Vec<Value>) {
    let report = garnet_check::check_module(module);
    let mut rows = Vec::with_capacity(report.errors.len());
    // check_module emits these passes' findings in their original order.
    // Join by variant and ordinal only. No diagnostic prose is parsed.
    let mut rescues = garnet_check::overcatch::overcatch_sites(module).into_iter();
    let mut loops = garnet_check::bounded_loop_report(module)
        .uncheckable_loops
        .into_iter();
    let mut trace = None;
    for err in &report.errors {
        let mut row = json!({
            "code":err.code(), "severity":Severity::from(err.severity()).wire(), "range":null
        });
        match err {
            CheckError::CapsCoverage {
                fn_name, missing, ..
            } => {
                let graph = trace.get_or_insert_with(|| CapsTrace::new(module));
                positions.anchor(&mut row, graph, fn_name);
                row["needs"] = json!({"kind":missing});
                let (resolution, path, primitive) = match graph.source(fn_name, missing) {
                    CapsRoute::AmbiguousOwner => ("ambiguous_owner", Vec::new(), None),
                    CapsRoute::AmbiguousTarget(path) => ("ambiguous_target", path, None),
                    CapsRoute::AmbiguousMethod(path, site) => {
                        row["unresolved_call_range"] = json!(site.map(|s| positions.range(s)));
                        ("ambiguous_target", path, None)
                    }
                    CapsRoute::QualifiedFallback(path, site) => {
                        row["unresolved_call_range"] = json!(site.map(|s| positions.range(s)));
                        ("unresolved", path, None)
                    }
                    CapsRoute::Unresolved => ("unresolved", Vec::new(), None),
                    CapsRoute::Resolved(path, end) => {
                        let kind = if path.iter().any(|s| s.resolution == "method_by_name") {
                            "method_by_name"
                        } else {
                            "static"
                        };
                        (kind, path, Some(end))
                    }
                };
                row["resolution"] = json!(resolution);
                if !path.is_empty() || primitive.is_some() {
                    let mut via = Vec::new();
                    for (i, step) in path.iter().enumerate() {
                        // Bound deep chains without implying a false edge.
                        if i == 3 && path.len() > 6 {
                            let mut omission = json!({"omitted_hops":path.len()-6,"range":null});
                            if path[3..path.len() - 3]
                                .iter()
                                .any(|s| s.resolution == "method_by_name")
                            {
                                omission["method_by_name"] = json!(true);
                            }
                            via.push(omission);
                        }
                        if i < 3 || path.len() - i <= 3 {
                            let mut hop = json!({"resolution":step.resolution,
                                "call_range":step.call_site.map(|s| positions.range(s))});
                            positions.anchor(&mut hop, graph, &step.target);
                            via.push(hop);
                        }
                    }
                    if let Some(primitive) = primitive {
                        via.push(json!({"primitive":primitive.target,"resolution":primitive.resolution,"range":null,
                            "call_range":primitive.call_site.map(|s|positions.range(s))}));
                    }
                    row["via"] = Value::Array(via);
                }
            }
            CheckError::OverCatch(_) => {
                if let Some(site) = rescues.next() {
                    row["range"] = positions.range(site.span);
                }
            }
            CheckError::BoundedLoop(_) => {
                if let Some(site) = loops.next() {
                    row["function"] = json!(site.function);
                    row["loop_kind"] = json!(site.kind);
                    row["range"] = positions.range(Span::new(site.span_start, site.span_len));
                }
            }
            _ => row["message"] = json!(err.to_string()),
        }
        rows.push(row);
    }
    (u8::from(!report.ok()), rows)
}

/// Zero-based UTF-16, exclusive end. Reject invalid byte spans, including a
/// lexer label covering only part of a Unicode scalar.
struct Positions<'a> {
    src: &'a str,
    starts: Vec<usize>,
}

impl<'a> Positions<'a> {
    fn new(src: &'a str) -> Self {
        let mut starts = vec![0];
        for (i, byte) in src.bytes().enumerate() {
            if byte == b'\n' || (byte == b'\r' && src.as_bytes().get(i + 1) != Some(&b'\n')) {
                starts.push(i + 1);
            }
        }
        Self { src, starts }
    }

    fn point(&self, byte: usize) -> Option<Value> {
        let line = self.starts.partition_point(|&start| start <= byte) - 1;
        let prefix = self.src.get(self.starts[line]..byte)?;
        Some(json!({"line":line, "character":prefix.encode_utf16().count()}))
    }

    fn range(&self, span: Span) -> Value {
        let end = span.start.checked_add(span.len).and_then(|b| self.point(b));
        match (self.point(span.start), end) {
            (Some(start), Some(end)) => json!({"start":start, "end":end}),
            _ => Value::Null,
        }
    }

    fn anchor(&self, row: &mut Value, graph: &CapsTrace, key: &str) {
        row["function"] = json!(key);
        row["range"] = graph.definition(key).map_or(Value::Null, |s| self.range(s));
        row["precision"] = json!((!row["range"].is_null()).then_some("function"));
    }
}
