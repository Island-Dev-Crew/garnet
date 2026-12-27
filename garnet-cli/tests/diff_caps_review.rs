//! End-to-end tests for the opt-in declaration-review stream.
use serde_json::{json, Value};
use std::path::Path;
use std::process::{Command, Output};

fn run(a: &Path, b: &Path, extra: &[&str]) -> Output {
    Command::new(env!("CARGO_BIN_EXE_garnet"))
        .arg("diff-caps")
        .args(extra)
        .arg(a)
        .arg(b)
        .output()
        .unwrap()
}

fn review(a: &Path, b: &Path, status: i32) -> Value {
    let out = run(a, b, &["--machine", "--review"]);
    assert_eq!(out.status.code(), Some(status), "{out:?}");
    if status == 2 {
        assert!(out.stdout.is_empty(), "{out:?}");
        assert!(!out.stderr.is_empty());
        return Value::Null;
    }
    assert_eq!(out.stdout, run(a, b, &["--review", "--machine"]).stdout);
    assert_eq!(out.stdout.iter().filter(|&&c| c == b'\n').count(), 1);
    let report: Value = serde_json::from_slice(&out.stdout).unwrap();
    assert_eq!(report["schema"], "garnet.diff-caps.review/1");
    assert_eq!(report["scope"], "declarations");
    assert_eq!(report["approval"], false);
    assert_eq!(report["exit_code"], status);
    report
}

fn pair(old: &str, new: &str, status: i32) -> Value {
    let temp = tempfile::tempdir().unwrap();
    let a = temp.path().join("old.garnet");
    let b = temp.path().join("new.garnet");
    std::fs::write(&a, old).unwrap();
    std::fs::write(&b, new).unwrap();
    review(&a, &b, status)
}

#[test]
fn dropped_annotation_is_distinct_from_deleted_function() {
    let source = "@caps()\ndef main() { 0 }";
    let dropped = pair(source, "def main() { 0 }", 1);
    assert_eq!(dropped["changes"][0]["kind"], "annotation_removed");
    assert_eq!(dropped["changes"][0]["at"], json!([[8, 0], [0, null]]));
    let deleted = pair(source, "", 1);
    assert_eq!(deleted["changes"][0]["kind"], "function_removed");
    assert_eq!(deleted["changes"][0]["at"], json!([[8, 0], null]));
}

#[test]
fn new_function_discloses_its_own_authority_even_when_total_is_unchanged() {
    let existing = "@caps(env)\ndef list_names() { 0 }\n";
    let new = format!("{existing}@caps(env)\ndef label_item() {{ 0 }}\n");
    let report = pair(existing, &new, 1);
    assert_eq!(report["gained"], json!([]));
    assert_eq!(report["changes"][0]["kind"], "function_added");
    assert_eq!(report["changes"][0]["name"], "label_item");
    assert_eq!(report["changes"][0]["gained"], json!(["env"]));
    assert_eq!(
        pair("", "def add() {0}", 1)["changes"][0]["at"],
        json!([null, [0, null]])
    );
}

#[test]
fn per_symbol_gain_requests_review_even_with_unchanged_total() {
    let temp = tempfile::tempdir().unwrap();
    let a = temp.path().join("before.garnet");
    let b = temp.path().join("after.garnet");
    std::fs::write(
        &a,
        "@caps(net)\ndef helper() {0}\n@caps()\ndef main() {0}\n",
    )
    .unwrap();
    std::fs::write(
        &b,
        "@caps(net)\ndef helper() {0}\n@caps(net)\ndef main() {0}\n",
    )
    .unwrap();
    let legacy = run(&a, &b, &["--machine"]);
    assert_eq!(legacy.status.code(), Some(0));
    let record: Value = serde_json::from_slice(&legacy.stdout).unwrap();
    assert_eq!(record["schema"], "garnet.diff-caps.machine/1");
    let report = review(&a, &b, 1);
    assert_eq!(report["gained"], json!([]));
    assert_eq!(report["changes"].as_array().unwrap().len(), 1);
    assert_eq!(report["changes"][0]["name"], "main");
    assert_eq!(report["changes"][0]["gained"], json!(["net"]));
    assert_eq!(review(&b, &a, 0)["changes"][0]["lost"], json!(["net"]));
}

#[test]
fn same_declarations_bind_distinct_sources_and_keep_clean_control() {
    let s = "@caps(fs, mem)\ndef main() {0}";
    let same = pair(s, s, 0);
    let reformat = pair(s, "@caps(mem, fs, fs)\ndef main() {1}", 0);
    assert_eq!(same["changes"], json!([]));
    assert_eq!(reformat["changes"], json!([]));
    assert_eq!(same["sources_blake3"][0].as_str().unwrap().len(), 64);
    assert_eq!(same["sources_blake3"][0], same["sources_blake3"][1]);
    assert_eq!(same["sources_blake3"][0], reformat["sources_blake3"][0]);
    assert_ne!(reformat["sources_blake3"][0], reformat["sources_blake3"][1]);
}

#[test]
fn canonical_names_and_byte_offsets_survive_unicode_directory_and_impl() {
    let temp = tempfile::tempdir().unwrap();
    let a = temp.path().join("a");
    let b = temp.path().join("b");
    let source = "module logger {\nstruct Db {}\nimpl Db {\n  def push(self) { \"🙂\" }\n}\n}\n";
    for d in [&a, &b] {
        std::fs::create_dir(d).unwrap();
        std::fs::write(d.join("same.garnet"), source).unwrap();
        std::fs::write(d.join("db.garnet"), source).unwrap();
    }
    let updated = source.replace("def push", "@caps(custom, net_internal, *)\n  def push");
    std::fs::write(b.join("db.garnet"), &updated).unwrap();
    let report = review(&a, &b, 1);
    let row = &report["changes"][0];
    assert_eq!(row["kind"], "annotation_added");
    assert_eq!(row["name"], "logger::Db::push");
    assert_eq!(row["file"], "db.garnet");
    assert_eq!(row["gained"], json!(["*", "custom", "net_internal"]));
    assert_eq!(row["at"][1][1], updated.find("@caps").unwrap());
    assert!(!report
        .to_string()
        .contains(&temp.path().display().to_string()));
    let before = "def a() { \"🙂\" }\n@caps()\ndef b() { 1 }";
    let after = before.replace("caps()", "caps(ffi)");
    assert_eq!(
        pair(before, &after, 1)["changes"][0]["at"][0][1],
        before.find("@caps").unwrap()
    );
}

#[test]
fn incomplete_or_ambiguous_inputs_are_unknown() {
    let ok = "def main() {0}\n";
    for bad in [
        "def main(",
        "def main(){0}\ndef main(){1}",
        "@caps(fs)\n@caps()\ndef main(){1}",
    ] {
        pair(ok, bad, 2);
        pair(bad, ok, 2);
    }
    let tmp = tempfile::tempdir().unwrap();
    let file = tmp.path().join("main.garnet");
    std::fs::write(&file, ok).unwrap();
    review(tmp.path(), &file, 2);
    std::fs::create_dir(tmp.path().join("target")).unwrap();
    review(tmp.path(), tmp.path(), 2);
    review(&file, &tmp.path().join("missing.garnet"), 2);
    for args in [
        &["--review"][..],
        &["--machine", "--review", "--review"],
        &["--review", "--machine", "extra"],
    ] {
        let out = run(&file, &file, args);
        assert_eq!(out.status.code(), Some(2));
        assert!(out.stdout.is_empty());
    }
}

#[cfg(unix)]
#[test]
fn linked_source_is_not_silently_substituted() {
    let tmp = tempfile::tempdir().unwrap();
    let real = tmp.path().join("source.garnet");
    let link = tmp.path().join("link.garnet");
    std::fs::write(&real, "def main(){0}").unwrap();
    std::os::unix::fs::symlink(&real, &link).unwrap();
    review(&link, &real, 2);
    review(tmp.path(), tmp.path(), 2);
}

#[test]
fn legacy_owner_labels_must_not_hide_a_moved_method() {
    let a = "impl Display for Point {\n@caps(fs)\ndef show(self) { 0 }\n}";
    let b = a.replace("Point", "Line");
    pair(a, &b, 2);
    let c = "impl Box<Int> {\n@caps(fs)\ndef show(self) { 0 }\n}";
    pair(c, &c.replace("Int", "Float"), 2);
    let d = "impl Box {\n@caps(fs)\ndef show(self) { 0 }\n}";
    pair(
        d,
        &d.replace("impl Box", "module Box").replace("self", ""),
        2,
    );
}

#[test]
fn raw_bytes_and_framed_review_digests_cover_each_side() {
    let old = "@caps()\r\ndef main() { \"📖\" }\r\n";
    let new = "@caps(fs)\ndef main() { 0 }\n";
    let doc = pair(old, new, 1);
    for (i, source) in [old, new].iter().enumerate() {
        let mut hash = blake3::Hasher::new_derive_key("garnet.diff-caps.review/1 sources");
        hash.update(&[0]);
        for field in ["", "v1.0", *source] {
            hash.update(&(field.len() as u64).to_le_bytes());
            hash.update(field.as_bytes());
        }
        assert_eq!(
            doc["sources_blake3"][i],
            hash.finalize().to_hex().to_string()
        );
        let raw = garnet_stdlib::crypto::sha256_hash(source.as_bytes());
        let expected = raw.iter().map(|b| format!("{b:02x}")).collect::<String>();
        assert_eq!(doc["files_sha256"][i][""], expected);
    }
}

#[test]
fn functionless_file_changes_are_structural_even_with_a_flat_surface() {
    let tmp = tempfile::tempdir().unwrap();
    let a = tmp.path().join("a");
    let b = tmp.path().join("b");
    for dir in [&a, &b] {
        std::fs::create_dir(dir).unwrap();
        std::fs::write(dir.join("main.garnet"), "@caps() def main() { 0 }").unwrap();
    }
    std::fs::write(b.join("load.garnet"), "let value = 1\n").unwrap();
    std::fs::write(b.join("empty.garnet"), "").unwrap();
    for (old, new, kind) in [(&a, &b, "file_added"), (&b, &a, "file_removed")] {
        let doc = review(old, new, 1);
        assert_eq!(doc["changes"], json!([]));
        assert_eq!(
            doc["file_changes"],
            json!([
                {"file":"empty.garnet","kind":kind},{"file":"load.garnet","kind":kind}
            ])
        );
        assert_eq!(doc["gained"], json!([]));
        assert_eq!(doc["lost"], json!([]));
    }
    assert_eq!(review(&b, &b, 0)["file_changes"], json!([]));
    assert_eq!(
        pair("def f() { 1 }", "def f() { 2 }", 0)["file_changes"],
        json!([])
    );
}
