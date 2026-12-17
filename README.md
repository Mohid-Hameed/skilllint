# skilllint

Lint agent skill folders offline.

Agent skills fail silently: bad frontmatter means the skill never loads, and a dead file path makes the agent run a command that does not exist. Vague or near-identical descriptions mean the agent never picks the skill, or picks the wrong one.

## Install

From a checkout, with Python 3.11 or newer:

```
uv tool install .
```

or `pip install .`. Both put a `skilllint` command on the path. The only runtime dependency is PyYAML.

## Usage

```
skilllint check [PATH ...] [--format text|json|sarif] [--fail-on error|warning|info|never] [--exit-zero] [--config PATH]
```

`check` takes SKILL.md files or directories (default: the current directory) and searches directories recursively, skipping `.git`, `node_modules` and `.venv`. Each problem is printed as `path:line: severity rule-id message`, followed by a summary line. The summary always uses the plural wording ("1 errors"). It counts errors, warnings and suppressions only: info findings are printed but not counted, and `--format json` reports them as `infos`.

```
$ skilllint check samples/frontmatter --exit-zero
samples/frontmatter/broken-name/SKILL.md:1: error SL003 frontmatter is missing required field 'name'
Checked 2 skills: 1 errors, 0 warnings, 0 suppressed
```

Exit codes:

| Code | Meaning |
| ---- | ------- |
| 0 | No finding at or above the `--fail-on` level, or `--fail-on never` / `--exit-zero` was given |
| 1 | At least one finding at or above the `--fail-on` level |
| 2 | Usage error, a missing path, or a SKILL.md that could not be read or is not UTF-8 (the other skills are still checked and reported) |

## Output format and failure level

`--format` picks the output: `text` (the default), `json` or `sarif`.

- `json` prints `{"version": 1, "summary": {"skills", "errors", "warnings", "infos", "suppressed"}, "findings": [{"rule", "severity", "path", "line", "message"}]}` with sorted keys and forward-slash paths.
- `sarif` prints a SARIF 2.1.0 log with one run: the `skilllint` driver, one entry per rule, and one result per finding. The `info` severity is reported at SARIF level `note`.

```
$ skilllint check samples/frontmatter --format json --exit-zero
{
  "findings": [
    {
      "line": 1,
      "message": "frontmatter is missing required field 'name'",
      "path": "samples/frontmatter/broken-name/SKILL.md",
      "rule": "SL003",
      "severity": "error"
    }
  ],
  "summary": {
    "errors": 1,
    "infos": 0,
    "skills": 2,
    "suppressed": 0,
    "warnings": 0
  },
  "version": 1
}
```

`--fail-on` sets the lowest severity that makes the exit code 1:

| Value | Exit code is 1 when there is |
| ----- | ---------------------------- |
| `error` (default) | an error |
| `warning` | an error or a warning |
| `info` | any finding |
| `never` | never |

`--exit-zero` is an alias for `--fail-on never` and wins over `--fail-on` if both are given. The exit code is 2 for unreadable files whatever the threshold. The document is still printed to stdout in that case, covering the skills that could be read, and the unreadable files are named on stderr.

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

## Rules

`skilllint rules` lists every rule and `skilllint explain SL204` prints the rationale and fix for one.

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

## Pre-commit

Add skilllint to `.pre-commit-config.yaml`, replacing `rev` with the latest release tag. The hook runs `skilllint check .` whenever a `SKILL.md`, a `.skilllint.toml` or a file under `scripts/`, `references/` or `assets/` changes.

```yaml
repos:
  - repo: https://github.com/Mohid-Hameed/skilllint
    rev: REPLACE_WITH_LATEST_TAG
    hooks:
      - id: skilllint
```

The hook's `files` pattern is `(^|/)(SKILL\.md|\.skilllint\.toml)$|(^|/)(scripts|references|assets)/`. It differs from the plain `SKILL\.md$|/(scripts|references|assets)/` in three ways. The anchors stop `OLD_SKILL.md` from matching. `scripts/` at the repository root matches, which a leading `/` would miss. A change to `.skilllint.toml` re-runs the check, because it can disable rules or change severities.

## Trigger quality

The agent picks a skill from its `description`, so these rules check the text without calling a model. All of them report at the line of the `description:` key, and skip skills whose description is missing or not text (SL002 and SL004 cover those).

- SL201 counts whitespace-separated words and wants at least 8.
- SL202 reports the first of these phrases, matched as whole words and ignoring case, across line folds: `helps with`, `a skill for`, `various`, `stuff`, `things`, `etc`, `and more`, `misc`. `etcd` does not match `etc`.
- SL203 looks for one of `use when`, `use this when`, `use for`, `when the user`, `when asked`.
- SL204 lowercases each description, keeps words of three or more letters, drops common filler (`the`, `and`, `with`, `use`, `when`, `user`, `skill` and similar) and compares the word sets of every pair of skills in the run by Jaccard similarity (shared words divided by all words). Pairs at 0.50 or above are reported once, on the skill whose path sorts later, naming the earlier one. If two checked skills share a folder name, the earlier one is named by its folder path as given on the command line.

The two skills in `samples/overlap` describe nearly the same job:

```
$ skilllint check samples/overlap --exit-zero
samples/overlap/pdf-tools/SKILL.md:3: warning SL204 description overlaps with skill 'pdf-helper' (similarity 0.92)
Checked 2 skills: 0 errors, 1 warnings, 0 suppressed
```

## Config and suppressions

`skilllint check` reads `.skilllint.toml` from `--config PATH`, or else from the first checked path or the nearest parent directory that has one. An unknown rule ID in the file is a usage error (exit 2).

```toml
disable = ["SL203"]

[severity]
SL104 = "warning"
```

Comments in SKILL.md silence findings for that file:

- `<!-- skilllint-disable SL202 SL203 -->` silences those rules for the whole file.
- `<!-- skilllint-disable-next-line SL101 -->` silences those rules on the next non-blank line.
- With no IDs, every rule is silenced.

Rule IDs are case-insensitive in both places. A comment inside a fenced code block or between backticks is documentation, not a directive, and is ignored. A comment that starts with `skilllint-disable` but is malformed (`SL101, SL103` with a comma) or names an unknown rule is reported on stderr with its file and line, and silences nothing.

Findings silenced by comments are counted in the summary line and in `summary.suppressed` of the JSON output. Rules turned off in `.skilllint.toml` are not counted. In `samples/configured`, the config disables SL203 and a comment silences two dead references:

```
$ skilllint check samples/configured --exit-zero
samples/configured/notes-skill/SKILL.md:3: warning SL201 description is too short to trigger reliably (3 words, want at least 8)
Checked 1 skills: 0 errors, 1 warnings, 2 suppressed
```

## How references are found

The body of SKILL.md (everything after the frontmatter) is scanned line by line for three kinds of path:

- Markdown link and image targets, `[text](target)`. URLs, `mailto:`, anything with a scheme and `#anchor`-only targets are ignored; `#anchor` and `?query` suffixes are stripped and `%20`-style escapes are decoded.
- Inline code spans. A span such as `python scripts/convert.py` is split into words and each word is tested.
- Words inside fenced code blocks.

A code or fenced word counts as a path when it contains a `/` or ends in `.py .sh .js .ts .md .json .yaml .yml .txt .csv .html`, has no glob or shell characters (`*?{}<>$`), and does not start with `-`.

Limits:

- SL101 checks a link target whatever it points at. A code or fenced path is checked only when its first part is a file or folder in the skill folder, or one of `scripts/`, `references/`, `assets/`, `templates/`. Examples such as `src/app.py` therefore stay quiet.
- SL102 looks at link targets only. `../x` or `/tmp/out.txt` in a command is usually an example of the user's own files.
- SL103 needs the file to exist and checks `.sh` and `.py` files only.
- SL104 is about the folder, not a line of SKILL.md, so it always reports at line 1. A file counts as referenced if its relative path appears anywhere in SKILL.md.
- Paths built at run time (`scripts/$NAME.py`) are not followed.

The sample in `samples/references` has one missing script and one unused asset:

```
$ skilllint check samples/references --exit-zero
samples/references/report-builder/SKILL.md:1: info SL104 bundled file is never referenced: assets/logo.txt
samples/references/report-builder/SKILL.md:10: error SL101 referenced file does not exist: scripts/convert.py
Checked 1 skills: 1 errors, 0 warnings, 0 suppressed
```
