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

#[test]
fn method_approximation_has_a_call_site_separate_from_the_definition() {
    let src="impl A { @caps(fs) def go(self) { fs::read_file(\"file\") } }\n@caps()\ndef main() { 1.go() }";
    let doc = trace(src, 1);
    let row = doc["diagnostics"]
        .as_array()
        .unwrap()
        .iter()
        .find(|d| d["function"] == "main")
        .unwrap();
    let hop = &row["via"][0];
    assert_eq!(hop["function"], "A::go");
    assert_eq!(hop["resolution"], "method_by_name");
    assert_eq!(hop["range"]["start"]["line"], 0);
    assert_eq!(hop["call_range"]["start"], json!({"line":2,"character":13}));
    assert_eq!(row["via"][1]["resolution"], "primitive");
    assert_eq!(row["via"][1]["call_range"]["start"]["line"], 0);
    assert!(row["via"][1]["range"].is_null());
}

#[test]
fn long_calls_omit_the_middle_without_claiming_an_edge() {
    let mut src = String::from("@caps()\ndef main() { f1() }\n");
    for i in 1..9 {
        src.push_str(&format!("@caps(fs) def f{i}() {{ f{}() }}\n", i + 1));
    }
    src.push_str("@caps(fs) def f9() { fs::read_file(\"x\") }");
    let doc = trace(&src, 1);
    let path = &doc["diagnostics"][0]["via"];
    assert_eq!(path.as_array().unwrap().len(), 8);
    assert_eq!(path[2]["function"], "f3");
    assert_eq!(path[3], json!({"omitted_hops":3,"range":null}));
    assert_eq!(path[4]["function"], "f7");
    assert_eq!(path[4]["call_range"]["start"]["line"], 7);
    assert_eq!(path[7]["primitive"], "fs::read_file");
}

#[test]
fn invalid_editions_and_links_never_get_a_clean_trace() {
    let tmp = tempfile::tempdir().unwrap();
    let file = tmp.path().join("main.garnet");
    std::fs::write(&file, "@caps() def main() { 1 }").unwrap();
    let run = |p: &std::path::Path| {
        Command::new(env!("CARGO_BIN_EXE_garnet"))
            .args(["check", "--format", "trace"])
            .arg(p)
            .output()
            .unwrap()
    };
    let manifest = tmp.path().join("Garnet.toml");
    std::fs::write(&manifest, "[project]\nedition = \"v9.9\"\n").unwrap();
    let check_bad = || {
        let out = run(&file);
        assert_eq!(out.status.code(), Some(2));
        let row = &serde_json::from_slice::<Value>(&out.stdout).unwrap()["diagnostics"][0];
        assert_eq!(row["code"], "manifest.bad_edition");
        assert_eq!(row.get("range"), Some(&Value::Null));
    };
    check_bad();
    #[cfg(unix)]
    {
        let target = tmp.path().join("elsewhere.toml");
        std::fs::rename(&manifest, &target).unwrap();
        std::fs::write(&target, "[project]\nedition = \"v1.0\"\n").unwrap();
        std::os::unix::fs::symlink(&target, &manifest).unwrap();
        check_bad();
        let link = tmp.path().join("link.garnet");
        std::os::unix::fs::symlink(&file, &link).unwrap();
        let refused = run(&link);
        assert_eq!(refused.status.code(), Some(2));
        assert!(refused.stdout.is_empty());
    }
}

#[test]
fn fragment_offsets_never_become_outer_file_call_ranges() {
    let doc = trace(r#"@caps() def main() { "value #{read_file(:file)}" }"#, 1);
    let row = doc["diagnostics"]
        .as_array()
        .unwrap()
        .iter()
        .find(|d| d["code"] == "check.caps_coverage")
        .unwrap();
    assert_eq!(row["via"][0]["primitive"], "fs::read_file");
    assert_eq!(row["via"][0].get("call_range"), Some(&Value::Null));
}

#[test]
fn uncertainty_stops_before_the_first_ambiguous_body_even_when_it_would_be_elided() {
    let mut src = String::from("@caps() def main() { f1() }\n@caps(fs) def f5() { 0 }\n");
    for i in 1..10 {
        src.push_str(&format!("@caps(fs) def f{i}() {{ f{}() }}\n", i + 1));
    }
    src.push_str("@caps(fs) def f10() { fs::read_file(\"x\") }");
    let doc = trace(&src, 1);
    let row = &doc["diagnostics"][0];
    assert_eq!(row["function"], "main");
    assert_eq!(row["resolution"], "ambiguous_target");
    let path = row["via"].as_array().unwrap();
    assert_eq!(path.len(), 5);
    assert_eq!(path[4]["function"], "f5");
    assert!(path[4]["range"].is_null());
    assert_eq!(path[4]["call_range"]["start"]["line"], 5);
    assert!(!row.to_string().contains("read_file"));
    assert_eq!(row["needs"]["kind"], "fs");
}

#[test]
fn module_name_collision_preserves_the_incoming_call_only() {
    let src = "def leaf() { 0 }\nmodule db { def leaf() { fs::read_file(\"x\") } }\n@caps() def main() { leaf() }";
    let doc = trace(src, 1);
    let row = doc["diagnostics"]
        .as_array()
        .unwrap()
        .iter()
        .find(|d| d["function"] == "main")
        .unwrap();
    assert_eq!(row["resolution"], "ambiguous_target");
    assert_eq!(row["via"].as_array().unwrap().len(), 1);
    assert_eq!(row["via"][0]["function"], "leaf");
    assert_eq!(row["via"][0]["call_range"]["start"]["line"], 2);
    assert_eq!(row["via"][0]["range"], Value::Null);
}

#[test]
fn duplicate_owner_has_no_route_or_definition() {
    let doc = trace(
        "@caps() def main() { 0 }\n@caps() def main() { fs::read_file(\"x\") }",
        1,
    );
    let row = doc["diagnostics"]
        .as_array()
        .unwrap()
        .iter()
        .find(|d| d["code"] == "check.caps_coverage")
        .unwrap();
    assert_eq!(row["resolution"], "ambiguous_owner");
    assert!(row["range"].is_null());
    assert!(row.get("via").is_none());
    assert_eq!(row["needs"]["kind"], "fs");
}

fn main_coverage(src: &str) -> Value {
    trace(src, 1)["diagnostics"]
        .as_array()
        .unwrap()
        .iter()
        .find(|d| d["function"] == "main" && d["code"] == "check.caps_coverage")
        .expect("main coverage")
        .clone()
}

#[test]
fn hidden_method_evidence_keeps_its_uncertainty() {
    let src = r#"
        @caps() def main() { a() }
        @caps(fs) def a() { b() }
        @caps(fs) def b() { c() }
        @caps(fs) def c() { 1.open() }
        impl A { @caps(fs) def open(self) { d() } }
        @caps(fs) def d() { e() }
        @caps(fs) def e() { f() }
        @caps(fs) def f() { g() }
        @caps(fs) def g() { fs::read_file("x") }"#;
    let row = main_coverage(src);
    assert_eq!(row["via"][3]["omitted_hops"], 2);
    assert_eq!(row["resolution"], "method_by_name");
    let ambiguous = main_coverage(&format!("{src}\nimpl B {{ def open(self) {{ 0 }} }}"));
    assert_eq!(ambiguous["resolution"], "ambiguous_target");
    assert_eq!(ambiguous["via"].as_array().unwrap().len(), 3);
    assert!(!ambiguous.to_string().contains("read_file"));
}

#[test]
fn multiple_method_owners_never_imply_a_chosen_receiver() {
    let a = r#"impl A { @caps(fs) def read(self) { fs::read_file("x") } }"#;
    for b in [
        r#"impl B { @caps(fs) def read(self) { fs::read_file("y") } }"#,
        "impl B { def read(self) { 0 } }",
    ] {
        for (x, y) in [(a, b), (b, a)] {
            let row = main_coverage(&format!("{x}\n{y}\n@caps() def main() {{ 1.read() }}"));
            assert_eq!(row["resolution"], "ambiguous_target");
            assert_eq!(row["needs"]["kind"], "fs");
            assert!(row.get("via").is_none());
            assert_eq!(row["unresolved_call_range"]["start"]["line"], 2);
        }
    }
}

#[test]
fn qualified_name_fallback_cannot_certify_a_specific_body() {
    let src = "def make() { fs::read_file(\"x\") }\nimpl R { def make() { 0 } }\n@caps() def main() { R::make() }";
    let row = main_coverage(src);
    assert_eq!(row["resolution"], "unresolved");
    assert!(row.get("via").is_none());
    assert_eq!(row["unresolved_call_range"]["start"]["line"], 2);
    let row = main_coverage("@caps() def main() { unknown::read_file(\"x\") }");
    assert_eq!(row["resolution"], "unresolved");
    assert!(row.get("via").is_none());
}
