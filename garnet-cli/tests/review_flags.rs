//! All opt-in review forms validate their own flags independent of order.
use std::process::{Command, Output};

fn invoke(args: &[&str]) -> Output {
    Command::new(env!("CARGO_BIN_EXE_garnet"))
        .args(args)
        .output()
        .unwrap()
}

#[test]
fn both_orders_reach_the_same_review_handler() {
    let dir = tempfile::tempdir().unwrap();
    let path = dir.path().join("example.garnet");
    std::fs::write(&path, "@caps(fs) def main() { 0 }").unwrap();
    let f = path.to_str().unwrap();
    for (first, second, exit) in [
        (
            vec!["check", "--format", "trace", f],
            vec!["check", f, "--format", "trace"],
            0,
        ),
        (
            vec!["caps", "--review-profile", f],
            vec!["caps", f, "--review-profile"],
            0,
        ),
        (
            vec!["diff-caps", "--machine", "--review", "--added", f],
            vec!["diff-caps", "--review", "--machine", "--added", f],
            1,
        ),
        (
            vec!["diff-caps", "--machine", "--review", "--removed", f],
            vec!["diff-caps", "--review", "--removed", "--machine", f],
            1,
        ),
    ] {
        let a = invoke(&first);
        let b = invoke(&second);
        assert_eq!(a.status.code(), Some(exit));
        assert_eq!(b.status.code(), Some(exit), "{second:?}");
        assert!(!a.stdout.is_empty());
        assert_eq!(a.stdout, b.stdout);
        assert_eq!(a.stderr, b.stderr);
    }
}

#[test]
fn malformed_review_commands_explain_the_selected_mode() {
    for (args, hint) in [
        (vec!["check", "--format", "trace"], "--format trace"),
        (
            vec!["check", "--suggest", "--format", "trace", "file"],
            "--format trace",
        ),
        (
            vec!["check", "--format", "trace", "--format", "json", "file"],
            "--format trace",
        ),
        (vec!["caps", "--review-profile"], "--review-profile"),
        (
            vec!["caps", "--review-profile", "--standard-profile", "file"],
            "--review-profile",
        ),
        (
            vec![
                "diff-caps",
                "--machine",
                "--review",
                "--removed",
                "--added",
                "file",
            ],
            "--added",
        ),
        (
            vec!["diff-caps", "--machine", "--review", "--removed", "a", "b"],
            "--removed",
        ),
    ] {
        let result = invoke(&args);
        assert_eq!(result.status.code(), Some(2));
        assert!(result.stdout.is_empty());
        assert!(
            String::from_utf8_lossy(&result.stderr).contains(hint),
            "{args:?}"
        );
    }
}

#[test]
fn multiple_rescues_and_loops_keep_their_own_coordinates() {
    let dir = tempfile::tempdir().unwrap();
    let path = dir.path().join("sites.garnet");
    std::fs::write(&path,"@caps() def main() { try { 1 } rescue e { 0 } }\n@caps() def other() { try { 2 } rescue e { 0 } }\nfn a() -> Int { while true { 0 }; 1 }\nfn b() -> Int { while true { 0 }; 2 }\n").unwrap();
    let result = invoke(&["check", "--format", "trace", path.to_str().unwrap()]);
    assert_eq!(result.status.code(), Some(1));
    let doc: serde_json::Value = serde_json::from_slice(&result.stdout).unwrap();
    let rows = doc["diagnostics"].as_array().unwrap();
    assert_eq!(rows.len(), 4);
    for (line, (row, column)) in rows.iter().zip([31, 32, 16, 16]).enumerate() {
        assert_eq!(
            row["range"]["start"],
            serde_json::json!({"line":line,"character":column})
        );
    }
    assert_eq!(rows[2]["function"], "a");
    assert_eq!(rows[3]["function"], "b");
}

#[test]
fn structural_change_names_inaccessible_input_instead_of_blame_on_usage() {
    let dir = tempfile::tempdir().unwrap();
    let missing = dir.path().join("missing.garnet");
    for flag in ["--added", "--removed"] {
        for source in [&missing, &dir.path().to_path_buf()] {
            let path = source.to_str().unwrap();
            let result = invoke(&["diff-caps", "--machine", "--review", flag, path]);
            assert_eq!(result.status.code(), Some(2));
            assert!(result.stdout.is_empty());
            let error = String::from_utf8_lossy(&result.stderr);
            assert!(error.contains(path) && !error.contains("usage:"), "{error}");
        }
    }
}

#[test]
fn declaration_profile_preserves_roles_and_excludes_unannotated_functions() {
    use serde_json::{json, Value};
    let tmp = tempfile::tempdir().unwrap();
    let f = tmp.path().join("decl.garnet");
    std::fs::write(&f,"module db { impl C { @caps(net, fs, net) def read(self) { 0 } } }\n@caps() def clean() { 0 }\ndef implicit() { fs::read_file(\"x\") }").unwrap();
    let run =
        |name: &std::path::Path| invoke(&["caps", "--review-profile", name.to_str().unwrap()]);
    for (input, prefix) in [(tmp.path(), "decl.garnet::"), (f.as_path(), "")] {
        let out = run(input);
        assert_eq!(out.status.code(), Some(0), "{out:?}");
        let v: Value = serde_json::from_slice(&out.stdout).unwrap();
        assert_eq!(v["schema"], "garnet.declarations/1");
        assert_eq!(v["role"], "declarations");
        assert_eq!(v["approval"], false);
        assert_eq!(v["status"], "draft-reference-seed");
        assert_eq!(v["producer"]["name"], "garnet");
        assert_eq!(
            v["surface"],
            json!({
                "aggregate":["fs","net"],"wildcard":false,"entries":[
                 {"kind":"function","name":format!("{prefix}clean"),"source_span":null,"capabilities":[]},
                 {"kind":"function","name":format!("{prefix}db::C::read"),"source_span":null,"capabilities":["fs","net"]}]
            })
        );
        for key in [
            "permissions",
            "grants",
            "entries",
            "derived_from",
            "ambient",
            "blind",
        ] {
            assert!(v.get(key).is_none());
        }
    }
    for src in [
        "def f() { 0 }\ndef f() { 0 }",
        "@caps() @caps(fs) def f() { 1 }",
        "def f(",
    ] {
        std::fs::write(&f, src).unwrap();
        let out = run(&f);
        assert_eq!(out.status.code(), Some(2));
        assert!(out.stdout.is_empty());
    }
    std::fs::write(&f, "@caps() def f() { 1 }").unwrap();
    std::fs::create_dir(tmp.path().join("target")).unwrap();
    let out = run(tmp.path());
    assert_eq!(out.status.code(), Some(2));
    assert!(out.stdout.is_empty());
}
