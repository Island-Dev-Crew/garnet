//! Review must expose actual syntax while keeping legacy authority and graph keys untouched.
use garnet_check::{
    capability_surface, capability_surface::capability_functions, caps_graph::CapsTrace,
};
use garnet_parser::parse_source;

#[test]
fn full_traversal_separates_impl_owner_and_qualified_names_from_surface() {
    let module =
        parse_source("def top() { 0 }\nmodule db { impl a::R { @caps(fs) def read(self) { 1 } } }")
            .unwrap();
    let rows = capability_functions(&module);
    assert_eq!(
        rows.iter()
            .map(|(name, _, owner)| (name.as_str(), owner.is_some()))
            .collect::<Vec<_>>(),
        [("top", false), ("db::a::R::read", true)]
    );
    let surface = capability_surface(&module);
    assert_eq!(surface.per_function.len(), 1);
    assert_eq!(surface.per_function[0].0, "db::a::R::read");
}

#[test]
fn unique_anchor_preserves_byte_offsets_and_duplicate_names_go_unknown() {
    let source = "def leaf() { 1 }\ndef leaf() { 2 }\n@caps() def main() { leaf() }";
    let module = parse_source(source).unwrap();
    let trace = CapsTrace::new(&module);
    assert!(trace.definition("leaf").is_none());
    assert!(trace.definition("absent").is_none());
    assert_eq!(
        trace.definition("main").unwrap().start,
        source.find("def main").unwrap()
    );
}
