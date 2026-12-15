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
