from __future__ import annotations

import re
import unicodedata
from collections import Counter
from collections.abc import Iterator
from itertools import combinations

from skilllint.findings import Severity
from skilllint.rules import Problem, SetProblem, rule, set_rule
from skilllint.skill import Skill

MIN_DESCRIPTION_WORDS = 8
VAGUE_PHRASES = (
    "helps with",
    "a skill for",
    "various",
    "stuff",
    "things",
    "etc",
    "and more",
    "misc",
)
TRIGGER_CLAUSES = ("use when", "use this when", "use for", "when the user", "when asked")

OVERLAP_THRESHOLD = 0.5
# Words that open most descriptions ("Use when the user asks to ...") say nothing about the
# topic, so counting them would make unrelated skills look alike.
STOPWORDS = frozenset(
    """
    the and for with this that are was were been being has have had can could will would
    should may might shall not but nor yet its their them they then than these those you your
    our from into onto over under about after before via per any all each other such
    use uses used using when whenever user users asks asked asking want wants need needs
    skill skills also just only more most some
    """.split()
)
WORD_PATTERN = re.compile(r"[^\W\d_]{3,}")


def _whole_word_alternatives(phrases: tuple[str, ...]) -> str:
    return (
        r"(?<!\w)("
        + "|".join(r"\s+".join(map(re.escape, phrase.split())) for phrase in phrases)
        + r")(?!\w)"
    )


# Whole-word match, so "etc" does not fire inside "etcd" and "use when" not inside "because when".
VAGUE_PATTERN = re.compile(_whole_word_alternatives(VAGUE_PHRASES), re.IGNORECASE)

TRIGGER_PATTERN = re.compile(_whole_word_alternatives(TRIGGER_CLAUSES), re.IGNORECASE)


def _description(skill: Skill) -> str | None:
    """The description text, or None when SL002/SL004 already cover a missing or odd one."""
    if skill.parse_error is not None:
        return None
    description = skill.frontmatter.get("description")
    if isinstance(description, str) and description.strip():
        return description
    return None


@rule(
    "SL201",
    "description-too-short",
    Severity.WARNING,
    "description has fewer than 8 words",
    "A very short description gives the agent too little to match against a request, "
    "so the skill is rarely picked.",
    "Write at least 8 words that name the task, the input and the output.",
)
def check_description_length_in_words(skill: Skill) -> Iterator[Problem]:
    description = _description(skill)
    if description is None:
        return
    words = len(description.split())
    if words < MIN_DESCRIPTION_WORDS:
        yield (
            skill.key_line("description"),
            f"description is too short to trigger reliably "
            f"({words} words, want at least {MIN_DESCRIPTION_WORDS})",
        )


@rule(
    "SL202",
    "vague-description",
    Severity.WARNING,
    "description uses vague wording",
    "Phrases such as 'helps with' or 'etc' fit almost any request, so the agent cannot "
    "tell when the skill applies.",
    "Replace the vague phrase with the concrete tasks, file types or tools the skill handles.",
)
def check_description_wording(skill: Skill) -> Iterator[Problem]:
    description = _description(skill)
    if description is None:
        return
    vague = VAGUE_PATTERN.search(description)
    if vague:
        yield (
            skill.key_line("description"),
            f"description uses vague wording: '{' '.join(vague.group(1).lower().split())}'",
        )


@rule(
    "SL203",
    "no-trigger-clause",
    Severity.INFO,
    "description has no trigger clause such as 'Use when'",
    "Agents pick a skill by matching the request to its description; a 'Use when' clause "
    "names the situations that should trigger it.",
    "Add a sentence such as 'Use when the user asks to merge or split PDF files.'",
)
def check_description_has_trigger_clause(skill: Skill) -> Iterator[Problem]:
    description = _description(skill)
    if description is None:
        return
    if not TRIGGER_PATTERN.search(description):
        yield (
            skill.key_line("description"),
            "description has no trigger clause such as 'Use when ...'",
        )


def _skill_label(skill: Skill, folder_names: Counter[str]) -> str:
    """Folder name, or the folder path as given on the command line when names repeat.

    The path is taken from the argument, not made relative to the working directory, so the
    message depends only on what the user typed.
    """
    if folder_names[skill.folder.name] == 1:
        return skill.folder.name
    return skill.path.parent.as_posix()


def tokenize(text: str) -> frozenset[str]:
    """Lowercase words of three or more letters, without stopwords."""
    # NFC first: a decomposed "ó" is "o" plus a combining mark, which would split the word.
    normalized = unicodedata.normalize("NFC", text.lower())
    return frozenset(WORD_PATTERN.findall(normalized)) - STOPWORDS


def jaccard(first: frozenset[str], second: frozenset[str]) -> float:
    union = first | second
    if not union:
        return 0.0
    return len(first & second) / len(union)


@set_rule(
    "SL204",
    "trigger-overlap",
    Severity.WARNING,
    "description overlaps with another skill's",
    "When two descriptions share most of their words, the agent may pick the wrong skill "
    "or neither.",
    "Reword each description to name what is distinct about its skill, or merge the two skills.",
)
def check_description_overlap(skills: list[Skill]) -> Iterator[SetProblem]:
    described = [
        (skill, tokenize(text))
        for skill in sorted(skills, key=lambda skill: str(skill.path))
        if (text := _description(skill)) is not None
    ]
    folder_names = Counter(skill.folder.name for skill in skills)
    # Same string order as Finding.sort_key, so the finding sits on the later printed skill.
    for (earlier, earlier_words), (later, later_words) in combinations(described, 2):
        similarity = jaccard(earlier_words, later_words)
        if similarity >= OVERLAP_THRESHOLD:
            yield (
                later,
                later.key_line("description"),
                f"description overlaps with skill '{_skill_label(earlier, folder_names)}' "
                f"(similarity {similarity:.2f})",
            )
