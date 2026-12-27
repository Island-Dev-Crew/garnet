//! Opt-in, source-bound static diagnostics from the real CLI.
use serde_json::{json, Value};
use std::process::Command;

fn trace(src: &str, exit: i32) -> Value {
    let dir = tempfile::tempdir().unwrap();
    let file = dir.path().join("example.garnet");
    std::fs::write(&file, src).unwrap();
    let run = || {
        Command::new(env!("CARGO_BIN_EXE_garnet"))
            .args(["check", "--format", "trace"])
            .arg(&file)
            .output()
            .unwrap()
    };
    let out = run();
    assert_eq!(out.status.code(), Some(exit), "{out:?}");
    let doc: Value = serde_json::from_slice(&out.stdout).unwrap();
    assert_eq!(run().stdout, out.stdout);
    assert_eq!(doc["lane"], "production");
    assert_eq!(doc["schema"], "garnet.trace/1");
    assert_eq!(doc["approval"], false);
    assert_eq!(doc["exit"], exit);
    assert_eq!(
        doc["source_blake3"],
        blake3::hash(src.as_bytes()).to_string()
    );
    assert_eq!(std::fs::read_to_string(&file).unwrap(), src);
    doc
}

#[test]
fn clean_is_not_approval_and_advice_is_not_fatal() {
    let doc = trace("@caps()\ndef main() { 1 }\n", 0);
    assert_eq!(doc["diagnostics"], json!([]));
    let doc = trace("@caps()\ndef main() { try { 1 } rescue e { 0 } }\n", 0);
    let row = &doc["diagnostics"][0];
    assert_eq!(row["code"], "check.over_catch");
    assert_eq!(row["severity"], "info");
    assert_eq!(row["range"]["start"]["line"], 1);
}

#[test]
fn capability_path_has_real_anchors_without_grants_or_edits() {
    let src =
        "@caps(fs)\r\ndef leaf() { fs::read_file(\"🦀\") }\r\n@caps()\r\ndef main() { leaf() }\r\n";
    let doc = trace(src, 1);
    let row = doc["diagnostics"]
        .as_array()
        .unwrap()
        .iter()
        .find(|d| d["code"] == "check.caps_coverage")
        .unwrap();
    assert_eq!(row["severity"], "error");
    assert_eq!(row["function"], "main");
    assert_eq!(row["needs"]["kind"], "fs");
    assert_eq!(row["precision"], "function");
    assert_eq!(row["range"]["start"], json!({"line": 3, "character": 0}));
    let path = row["via"].as_array().unwrap();
    assert_eq!(path[0]["function"], "leaf");
    assert_eq!(path[0]["precision"], "function");
    assert_eq!(path[0]["range"]["start"]["line"], 1);
    let end = "def leaf() { fs::read_file(\"🦀\") }"
        .encode_utf16()
        .count();
    assert_eq!(
        path[0]["range"]["end"],
        json!({"line": 1, "character": end})
    );
    assert_eq!(path[1]["primitive"], "fs::read_file");
    assert_eq!(path[1].get("range"), Some(&Value::Null));
    for key in ["grants", "edits", "suggestions"] {
        assert!(row.get(key).is_none() && doc.get(key).is_none());
    }
}

#[test]
fn ambiguous_names_and_message_only_errors_do_not_get_guessed_ranges() {
    let src =
        "def leaf() { 0 }\ndef leaf() { fs::read_file(\"a\") }\n@caps()\ndef main() { leaf() }\n";
    let doc = trace(src, 1);
    let row = doc["diagnostics"]
        .as_array()
        .unwrap()
        .iter()
        .find(|d| d["code"] == "check.caps_coverage")
        .unwrap();
    assert_eq!(row["via"][0]["function"], "leaf");
    assert_eq!(row["via"][0].get("range"), Some(&Value::Null));
    let doc = trace("def main() { 1 }\n", 1);
    let row = &doc["diagnostics"][0];
    assert_eq!(row["code"], "check.annotation_error");
    assert_eq!(row.get("range"), Some(&Value::Null));
}

#[test]
fn parse_error_is_unknown_with_a_utf16_range() {
    let doc = trace("@caps()\r\ndef main() { \"🦀\" $ }\r\n", 2);
    let row = &doc["diagnostics"][0];
    assert_eq!(row["code"], "parse.unexpected_char");
    assert_eq!(row["severity"], "error");
    assert_eq!(
        row["range"],
        json!({
            "start": {"line": 1, "character": 18},
            "end": {"line": 1, "character": 19}
        })
    );
}

#[test]
fn unreadable_file_has_no_source_bound_trace() {
    let dir = tempfile::tempdir().unwrap();
    let out = Command::new(env!("CARGO_BIN_EXE_garnet"))
        .args(["check", "--format", "trace"])
        .arg(dir.path().join("absent.garnet"))
        .output()
        .unwrap();
    assert_eq!(out.status.code(), Some(2));
    assert!(out.stdout.is_empty());
    assert!(String::from_utf8_lossy(&out.stderr).contains("failed to read"));
}
