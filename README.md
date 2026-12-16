# skilllint

Lint agent skill folders offline.

Agent skills fail silently: bad frontmatter means the skill never loads, and a dead file path makes the agent run a command that does not exist. Vague or near-identical descriptions mean the agent never picks the skill, or picks the wrong one.

## Usage

```
skilllint check [PATH ...] [--exit-zero]
```

`check` takes SKILL.md files or directories (default: the current directory) and searches directories recursively, skipping `.git`, `node_modules` and `.venv`. Each problem is printed as `path:line: severity rule-id message`, followed by a summary line. The summary always uses the plural wording ("1 errors").

```
$ skilllint check samples/frontmatter --exit-zero
samples/frontmatter/broken-name/SKILL.md:1: error SL003 frontmatter is missing required field 'name'
Checked 2 skills: 1 errors, 0 warnings
```

Exit codes:

| Code | Meaning |
| ---- | ------- |
| 0 | No errors, or `--exit-zero` was given |
| 1 | At least one error finding |
| 2 | Usage error, a missing path, or a SKILL.md that could not be read or is not UTF-8 (the other skills are still checked and reported) |

## Rules

| ID | Severity | Reports |
| -- | -------- | ------- |
| SL001 | error | No YAML frontmatter, or the closing `---` is missing |
| SL002 | error | Frontmatter is not valid YAML, or not a mapping |
| SL003 | error | Missing `name` |
| SL004 | error | Missing `description` |
| SL005 | error | `name` is not lowercase letters, digits and single hyphens, or is over 64 characters |
| SL006 | warning | `name` differs from the folder name |
| SL007 | error | `description` is over 1024 characters |
| SL008 | info | Unknown key (allowed: name, description, license, allowed-tools, metadata, compatibility) |
| SL101 | error | A file referenced from SKILL.md does not exist in the skill folder |
| SL102 | error | A link target escapes the skill folder (`../` or an absolute path) |
| SL103 | warning | A referenced `.sh` or `.py` file has no exec bit and no `#!` first line |
| SL104 | info | A file under `scripts/`, `references/` or `assets/` is never referenced in SKILL.md |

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
Checked 1 skills: 1 errors, 0 warnings
```
