//! `garnet caps <path>` — emit the S36 capability manifest as deterministic JSON.
//!
//! Builds the merged capability surface (S35) for a `.garnet` file (per-program)
//! or a directory (per-package) via [`crate::cap_manifest::surface_for_path`],
//! wrapped in a schema-versioned [`CapabilityManifest`]. The artifact S37
//! `diff-caps` compares and S38 `seal` embeds.

use crate::cap_manifest::{surface_for_path, CapabilityManifest};
use std::path::PathBuf;
use std::process::ExitCode;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum CapsFormat {
    Internal,
    StandardProfile,
}

pub fn run(path: PathBuf, format: CapsFormat) -> ExitCode {
    match surface_for_path(&path) {
        Ok(surface) => {
            let manifest = CapabilityManifest::from_surface(surface);
            let json = match format {
                CapsFormat::Internal => manifest.to_json(),
                CapsFormat::StandardProfile => manifest.to_standard_profile_json(),
            };
            println!("{json}");
            ExitCode::SUCCESS
        }
        Err(message) => {
            eprintln!("garnet caps: {message}");
            if message.contains("no .garnet files") {
                ExitCode::from(2)
            } else {
                ExitCode::from(1)
            }
        }
    }
}

/// Emit declarations for inspection, with an explicit role distinct from grant manifests.
pub fn review(args: &[String]) -> ExitCode {
    let path = match args {
        [flag, path] if flag == "--review-profile" && !path.starts_with("--") => {
            PathBuf::from(path)
        }
        [path, flag] if flag == "--review-profile" && !path.starts_with("--") => {
            PathBuf::from(path)
        }
        _ => {
            eprintln!("usage: garnet caps --review-profile PATH");
            return ExitCode::from(2);
        }
    };
    let result = super::diff_caps_review::declared_surface(&path).and_then(|surface| {
        let draft = CapabilityManifest::from_surface(surface).to_standard_profile_json();
        let mut profile: serde_json::Value =
            serde_json::from_str(&draft).map_err(|e| e.to_string())?;
        profile["schema"] = "garnet.declarations/1".into();
        profile["role"] = "declarations".into();
        profile["approval"] = false.into();
        Ok(profile)
    });
    match result {
        Ok(profile) => {
            println!("{profile}");
            ExitCode::SUCCESS
        }
        Err(message) => {
            eprintln!("garnet caps: cannot review declarations: {message}");
            ExitCode::from(2)
        }
    }
}
