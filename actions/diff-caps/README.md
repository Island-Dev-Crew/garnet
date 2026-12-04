# Garnet Capability Diff Action (`actions/diff-caps`)

Zero-external-dependency composite GitHub Action that runs `garnet diff-caps --machine` on every changed `.garnet` file in a pull request or commit range, writes a Markdown table to `$GITHUB_STEP_SUMMARY`, exports structured outputs, and optionally maintains one idempotent PR comment.

## Minimal Usage

```yaml
name: Garnet capability diff

on:
  pull_request:

permissions:
  contents: read

jobs:
  diff-caps:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0

      - name: Check declared capability changes
        id: caps
        uses: Island-Dev-Crew/garnet/actions/diff-caps@v0.8.5
        with:
          garnet-version: "0.8.5"
          fail-on-widen: "true"
```

## Optional PR Comment Example

Pass `github-token` explicitly and grant `pull-requests: write` only when `comment-pr: "true"` is enabled:

```yaml
permissions:
  contents: read
  pull-requests: write

steps:
  - uses: actions/checkout@v4
    with:
      fetch-depth: 0

  - uses: Island-Dev-Crew/garnet/actions/diff-caps@v0.8.5
    with:
      garnet-version: "0.8.5"
      fail-on-widen: "true"
      comment-pr: "true"
      github-token: ${{ secrets.GITHUB_TOKEN }}
```

## Inputs

| Input | Default | Description |
| --- | --- | --- |
| `base-ref` | PR base SHA or `HEAD~1` | Base git ref or commit SHA to compare against. |
| `head-ref` | `HEAD` | Head git ref or commit SHA to inspect. |
| `paths` | `""` | Optional whitespace- or newline-separated path prefixes or glob patterns limiting which changed `.garnet` files are checked. |
| `fail-on-widen` | `"true"` | Exit non-zero (`1`) when any `.garnet` file widens declared capabilities or introduces `@caps(*)`. |
| `comment-pr` | `"false"` | Create or update one idempotent PR comment marked with `<!-- garnet-diff-caps-action -->`. Requires explicit `github-token`. |
| `garnet-bin` | `""` | Explicit path to an existing `garnet` binary. Takes precedence over `PATH` and `garnet-version`. |
| `garnet-version` | `""` | Garnet release version (for example `0.8.5`) to download and SHA-256 verify against `SHA256SUMS` when `garnet-bin` is unset and matching `garnet` is not on `PATH`. |
| `github-token` | `""` | Explicit GitHub token used solely for PR comments when `comment-pr` is `"true"`. Ambient `GITHUB_TOKEN`/`GH_TOKEN` variables are never inherited implicitly. |

## Outputs

| Output | Description |
| --- | --- |
| `verdict` | Overall verdict: `unchanged`, `narrowed`, `widened`, `added`, `removed`, or `error`. |
| `widened-count` | Number of changed `.garnet` files that widened declared capabilities (including newly added `.garnet` files declaring capabilities). |
| `files-checked` | Total number of changed `.garnet` files inspected. |
| `report-json` | Absolute path to the generated JSON report (`garnet.diff-caps.action/1`). |

## Verdict Semantics

- **`error` (exit `2`, always fail-closed):** Invalid input/ref, git failure, parse error, symlinked `.garnet` file, non-total walk, or malformed checker JSON.
- **`widened` (exit `1` when `fail-on-widen: "true"`, `0` when `"false"`):** Any modified, renamed, or newly added `.garnet` file gains an aggregate capability or introduces `@caps(*)`.
- **`narrowed` / `added` / `removed` / `unchanged` (exit `0`):** No file expanded the declared capability surface (`added` applies to newly added pure `.garnet` files with no declared capabilities).

> Scope: `garnet diff-caps` compares declared capability surfaces only; it does not prove the absence of undeclared authority, and bound annotations are outside this surface.

## Security Properties

- **Zero external action dependencies:** `action.yml` invokes `python3 -I` on pure Python 3 stdlib code and never interpolates `${{ inputs.* }}` inside `run:`.
- **No shell execution:** Every `git` and `garnet` call uses explicit `subprocess.run` argv lists with `stdin=DEVNULL` and bounded timeouts; git refs are strictly validated (rejecting leading `-` and range/reflog syntax) and resolved to 40-char commit OIDs before diffing.
- **Injection-safe outputs & summaries:** `$GITHUB_OUTPUT` writes use cryptographically random heredoc delimiters (`O_NOFOLLOW`), and Markdown cells escape pipes, HTML tags, and backtick runs.
- **Strict HTTP & token hygiene:** PR comments only send `Authorization: Bearer` to exact `https://api.github.com` URLs with HTTP redirects refused, never read ambient tokens, and never write tokens to stdout, stderr, or `report.json`.
- **Verified release downloads:** When `garnet-version` downloads a release archive, every redirect hop is restricted to allowlisted HTTPS GitHub release hosts and the archive SHA-256 is verified against `SHA256SUMS` before safely extracting only the `garnet` binary.
