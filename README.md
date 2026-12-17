# skilllint

Lint agent skill folders (SKILL.md plus bundled files) offline: frontmatter, dead file references, and descriptions too vague or too similar to trigger.

## The problem

Agent skills are folders with a `SKILL.md` file (YAML frontmatter plus Markdown instructions) and bundled scripts, references and assets. Claude Code, Codex and Cursor load them, and a broken skill fails silently:

- Bad frontmatter means the skill never loads.
- A dead `scripts/convert.py` path means the agent runs a command that does not exist.
- A vague description means the agent never picks the skill. Two near-identical descriptions mean it may pick the wrong one.

Today authors find out only when an agent misbehaves. skilllint is an offline CLI that checks a folder of skills and reports each problem with a file, a line and a rule ID. It prints text, JSON or SARIF and exits non-zero, so it fits in a pre-commit hook or CI.

## How it works

The pipeline is discover, parse, rules, suppress, report.

```mermaid
flowchart LR
  A[CLI args] --> B[discover SKILL.md files]
  B --> C[parse Skill: frontmatter + body lines]
  C --> D[per-skill rules SL0xx SL1xx SL2xx]
  C --> E[set rules: description overlap SL204]
  F[.skilllint.toml] --> G[config: disable / severity]
  D --> H[findings]
  E --> H
  H --> G
  G --> I[inline suppressions]
  I --> J{format}
  J --> K[text]
  J --> L[JSON]
  J --> M[SARIF 2.1.0]
  I --> N[exit code via --fail-on]
```

Data flow:

1. `discover.py` walks the given paths and collects every `SKILL.md`, skipping `.git`, `node_modules` and `.venv`. The skill folder is the parent directory of each `SKILL.md`.
2. `skill.py` parses each file into a `Skill` dataclass: path, folder, raw text, frontmatter dict (PyYAML `safe_load`), frontmatter end line, body lines with absolute line numbers, and a parse error if one occurred.
3. `rules/` holds plain functions registered with a `@rule(...)` decorator. Per-skill rules take one `Skill` and yield findings. Set rules take the whole list of skills and are used for cross-skill overlap. Modules: `frontmatter.py` (SL0xx), `references.py` (SL1xx, which uses `refs.py` to pull path candidates out of body lines) and `trigger.py` (SL2xx).
4. `findings.py` defines `Severity` (error, warning, info) and a frozen `Finding` (rule ID, severity, path, line, message). Findings are sorted by path, line and rule ID so output is stable.
5. `config.py` loads `.skilllint.toml` with `tomllib`, which can disable rules or override severities. `suppress.py` applies `<!-- skilllint-disable ... -->` and `<!-- skilllint-disable-next-line ... -->` comments.
6. `output/` has `text.py`, `json_out.py` and `sarif.py`. Each takes the findings and returns a string.
7. `cli.py` uses argparse with `check`, `rules` and `explain` subcommands and the flags `--format`, `--fail-on`, `--exit-zero` and `--config`. The exit code is 1 if any finding is at or above the fail-on level, 0 otherwise, and 2 on usage errors.

The only runtime dependency is PyYAML. Nothing touches the network.

Main trade-offs:

- **Fixed heuristics, no model.** Description checks (length, vague phrases, a "use when" style clause) are word lists and counts. They run offline and give the same result every time, but they cannot judge meaning.
- **Word overlap, not semantics.** SL204 compares content-word sets with Jaccard similarity. It catches descriptions that share most of their words. It will miss two descriptions that mean the same thing in different words.
- **Path detection is conservative.** Links are always checked. Paths in inline code and fenced blocks are checked only when they start with something in the skill folder or with `scripts/`, `references/`, `assets/` or `templates/`, so examples like `src/app.py` stay quiet. Paths built at run time (`scripts/$NAME.py`) are not followed.
- **One dependency.** PyYAML parses frontmatter. Everything else is the standard library.

## What's different

| | skilllint | markdownlint | Show HN SKILL.md linter | skill-creator templates / manual review |
| --- | --- | --- | --- | --- |
| Knows skill frontmatter fields | Yes (SL001 to SL008) | No | Yes | Templates only; nothing checked afterwards |
| Resolves referenced files against the skill folder | Yes (SL101 to SL104) | No | No, checks `SKILL.md` alone | No |
| Flags paths that escape the folder, scripts without shebang or exec bit, unreferenced bundled files | Yes | No | No | No |
| Description quality checks (length, vague wording, trigger clause) | Yes (SL201 to SL203) | No | Rule-based checks on `SKILL.md` | Manual |
| Compares descriptions across sibling skills | Yes (SL204) | No | No | Manual; easy to miss with dozens of skills |
| SARIF 2.1.0 output for code-scanning UIs | Yes | Not claimed here | No | No |
| Config file and inline suppressions | `.skilllint.toml` and HTML comments | Not compared here | Not compared here | n/a |

The markdownlint and Show HN comparisons are based on what each tool is described to check. skilllint does not replace markdownlint for general Markdown style.

## Quickstart

Requires Python 3.11 or newer. The steps are the same on macOS and Linux.

1. Install [uv](https://docs.astral.sh/uv/) if you do not have it (on macOS, `brew install uv` also works):

   ```
   curl -LsSf https://astral.sh/uv/install.sh | sh
   ```

2. Clone the repository and install the dependencies:

   ```
   git clone https://github.com/Mohid-Hameed/skilllint
   cd skilllint
   uv sync
   ```

3. Run it from the checkout with `uv run skilllint ...`. To put a `skilllint` command on your path instead, run `uv tool install .` (or `pip install .`) from the checkout.

### Usage

```
skilllint check [PATH ...] [--format text|json|sarif] [--fail-on error|warning|info|never] [--exit-zero] [--config PATH]
skilllint rules
skilllint explain RULE_ID
```

`check` takes `SKILL.md` files or directories (default: the current directory) and searches directories recursively. Each finding is printed as `path:line: severity rule-id message`, followed by a summary line.

Exit codes: 0 when no finding is at or above the `--fail-on` level (or `--fail-on never` / `--exit-zero` is given), 1 when at least one is, and 2 for a usage error, a missing path, or a `SKILL.md` that cannot be read.

Broken frontmatter:

```
$ uv run skilllint check samples/frontmatter --exit-zero
samples/frontmatter/broken-name/SKILL.md:1: error SL003 frontmatter is missing required field 'name'
Checked 2 skills: 1 errors, 0 warnings, 0 suppressed
```

A dead script path and an unused bundled file:

```
$ uv run skilllint check samples/references --exit-zero
samples/references/report-builder/SKILL.md:1: info SL104 bundled file is never referenced: assets/logo.txt
samples/references/report-builder/SKILL.md:10: error SL101 referenced file does not exist: scripts/convert.py
Checked 1 skills: 1 errors, 0 warnings, 0 suppressed
```

Two skills with near-identical descriptions:

```
$ uv run skilllint check samples/overlap --exit-zero
samples/overlap/pdf-tools/SKILL.md:3: warning SL204 description overlaps with skill 'pdf-helper' (similarity 0.92)
Checked 2 skills: 0 errors, 1 warnings, 0 suppressed
```

Config and suppressions. In `samples/configured`, the config disables SL203 and comments in `SKILL.md` silence two dead references. The summary counts the two comment suppressions:

```
$ uv run skilllint check samples/configured --exit-zero
samples/configured/notes-skill/SKILL.md:3: warning SL201 description is too short to trigger reliably (3 words, want at least 8)
Checked 1 skills: 0 errors, 1 warnings, 2 suppressed
```

Explain a rule:

```
$ uv run skilllint explain SL204
SL204 trigger-overlap (warning)

description overlaps with another skill's

Why it matters: When two descriptions share most of their words, the agent may pick the wrong skill or neither.

How to fix: Reword each description to name what is distinct about its skill, or merge the two skills.
```

SARIF output for code scanning: `uv run skilllint check samples/references --format sarif --exit-zero` prints a SARIF 2.1.0 log with one run, the `skilllint` driver (version 0.1.0), one entry per rule, and one result per finding. The `info` severity is reported at SARIF level `note`. For the run above, SL104 appears at level `note` on line 1 and SL101 at level `error` on line 10.

### Configuration

`skilllint check` reads `.skilllint.toml` from `--config PATH`, or else from the first checked path or its nearest parent directory that has one. An unknown rule ID in the file is a usage error (exit 2).

```toml
disable = ["SL203"]

[severity]
SL104 = "warning"
```

Comments in `SKILL.md` silence findings for that file:

- `<!-- skilllint-disable SL202 SL203 -->` silences those rules for the whole file.
- `<!-- skilllint-disable-next-line SL101 -->` silences those rules on the next non-blank line.
- With no IDs, every rule is silenced.

Comments inside fenced code blocks or backticks are ignored. Malformed comments or unknown rule IDs are reported on stderr and silence nothing.

### Pre-commit and CI

The repository ships a `.pre-commit-hooks.yaml`. Add it to `.pre-commit-config.yaml` and replace `rev` with a release tag:

```yaml
repos:
  - repo: https://github.com/Mohid-Hameed/skilllint
    rev: REPLACE_WITH_LATEST_TAG
    hooks:
      - id: skilllint
```

To upload findings to GitHub code scanning, write the SARIF file and let the upload step run even when the check fails:

```yaml
name: skilllint
on: [push, pull_request]
jobs:
  lint:
    runs-on: ubuntu-latest
    permissions:
      contents: read
      security-events: write
    steps:
      - uses: actions/checkout@v4
      - uses: astral-sh/setup-uv@v5
      - run: uv run skilllint check . --format sarif --fail-on warning > skilllint.sarif
      - uses: github/codeql-action/upload-sarif@v3
        if: always()
        with:
          sarif_file: skilllint.sarif
```

### Rules

| ID | Slug | Severity | Summary |
| -- | ---- | -------- | ------- |
| SL001 | missing-frontmatter | error | No YAML frontmatter, or the closing --- is missing |
| SL002 | invalid-yaml | error | Frontmatter is not valid YAML, or not a mapping |
| SL003 | missing-name | error | Frontmatter has no name |
| SL004 | missing-description | error | Frontmatter has no description |
| SL005 | invalid-name | error | name is not lowercase letters, digits and single hyphens, or is over 64 characters |
| SL006 | name-folder-mismatch | warning | name differs from the folder name |
| SL007 | description-too-long | error | description is over 1024 characters |
| SL008 | unknown-key | info | Frontmatter has an unknown key |
| SL101 | missing-file | error | A file referenced from SKILL.md does not exist |
| SL102 | reference-escapes-folder | error | A link target escapes the skill folder |
| SL103 | script-not-runnable | warning | A referenced script has no exec bit and no shebang |
| SL104 | unreferenced-file | info | A bundled file is never referenced in SKILL.md |
| SL201 | description-too-short | warning | description has fewer than 8 words |
| SL202 | vague-description | warning | description uses vague wording |
| SL203 | no-trigger-clause | info | description has no trigger clause such as 'Use when' |
| SL204 | trigger-overlap | warning | description overlaps with another skill's |

### Not yet implemented

None. All planned features are implemented.

## Project structure and tests

```
src/skilllint/
  cli.py          argparse CLI: check, rules, explain
  discover.py     find SKILL.md files
  skill.py        parse a SKILL.md into a Skill
  refs.py         extract path candidates from the body
  findings.py     Severity, Finding, Summary
  config.py       .skilllint.toml loading
  suppress.py     inline disable comments
  rules/          frontmatter.py, references.py, trigger.py
  output/         text.py, json_out.py, sarif.py
samples/          example skill folders used in this README
tests/            pytest suite
.pre-commit-hooks.yaml
```

Run the tests:

```
uv run pytest
```

## About

This project was planned and built by an autonomous multi-agent pipeline (AutonomousLab) under the owner's account.
