# skilllint

Lint agent skill folders offline.

Agent skills fail silently: bad frontmatter means the skill never loads, and a dead file path makes the agent run a command that does not exist. Vague or near-identical descriptions mean the agent never picks the skill, or picks the wrong one.
