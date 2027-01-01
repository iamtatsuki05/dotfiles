"""Edit-prompt bank and the two-step synthetic-mirror prompts for stage 2 (generate).

The bank follows the categories of EditLens table 13 so edit strength varies from a typo fix to a full paraphrase.
Prompt ids are hashed into a train/test split so held-out prompts can measure how a detector handles unseen
instructions. Kept free of project imports: Colab uploads this file next to generate.py.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

# Hash threshold, not an exact share: with these 60 ids it holds out 10 (about 15%) and no category is fully held out.
TEST_FRACTION = 0.25

# Shared tail: every instruction must keep the language and return nothing but the text.
SUFFIX = (
    " Keep the passage in its original language. Return only the edited text, with no explanation, preface, "
    "heading, or quotation marks around it."
)


@dataclass(frozen=True)
class Prompt:
    prompt_id: str
    category: str
    instruction: str


_BODIES: dict[str, tuple[str, ...]] = {
    "grammar_fix": (
        "Fix any grammar, spelling, and punctuation errors in the following passage. Change nothing else.",
        "Correct only the typos and obvious mistakes in this passage and leave the wording as it is.",
        "Proofread the passage. Fix errors but do not rephrase anything that is already correct.",
        "Fix the grammar and punctuation of the passage with as few changes as possible.",
        "Act as a copy editor: correct mechanical errors only and keep the author's phrasing.",
    ),
    "light_polish": (
        "Lightly polish the following passage so it reads more smoothly, keeping the meaning and structure.",
        "Make small improvements to word choice and flow in this passage without changing its content.",
        "Improve the passage slightly. Touch only the sentences that read awkwardly.",
        "Smooth out the rough spots in this passage while keeping most of the original wording.",
        "Give the passage a light edit for readability and keep it recognizably the same text.",
    ),
    "tone_style": (
        "Rewrite the passage in a warmer, more conversational tone.",
        "Rewrite the passage in a confident, direct tone.",
        "Rewrite the passage in a neutral, objective tone suitable for a reference work.",
        "Make the passage more vivid and engaging while keeping every fact.",
        "Rewrite the passage so it sounds like a thoughtful professional writing for colleagues.",
    ),
    "formal_up": (
        "Make the passage more formal and professional.",
        "Rewrite the passage in a formal register suitable for an official document.",
        "Raise the formality of the passage: remove colloquial expressions and contractions.",
        "Rewrite the passage the way a careful business writer would phrase it.",
    ),
    "formal_down": (
        "Make the passage more casual and relaxed.",
        "Rewrite the passage in a friendly, informal register, as if talking to a friend.",
        "Lower the formality of the passage: use everyday expressions and simpler phrasing.",
        "Rewrite the passage so it sounds natural in a casual blog post.",
    ),
    "concision": (
        "Make the passage more concise without losing any key information.",
        "Cut the passage down by removing redundancy and filler.",
        "Shorten the passage to roughly two thirds of its length while keeping its main points.",
        "Tighten the passage: merge repetitive sentences and drop unnecessary words.",
        "Rewrite the passage as briefly as possible while keeping every important fact.",
    ),
    "expansion": (
        "Expand the passage with more detail and explanation while staying on topic.",
        "Elaborate on the ideas in the passage so it becomes noticeably longer and richer.",
        "Add helpful context and examples to the passage without changing its claims.",
        "Rewrite the passage at greater length, spelling out points that are only implied.",
        "Develop the passage further by giving each main point a fuller treatment.",
    ),
    "clarity_restructure": (
        "Improve the clarity of the passage by reorganizing its sentences into a more logical order.",
        "Restructure the passage so the main point comes first and the supporting details follow.",
        "Rewrite the passage to be clearer and easier to follow, splitting long sentences where needed.",
        "Reorganize the passage for better flow and remove ambiguity.",
        "Make the passage easier to understand by clarifying vague statements and fixing the structure.",
    ),
    "one_paragraph": (
        "Rewrite only one paragraph of the passage (choose the one that benefits most) and leave the rest unchanged.",
        "Pick the weakest paragraph in the passage and rewrite it; copy every other paragraph exactly.",
        "Rewrite just the first paragraph and keep all other text exactly as written.",
        "Rewrite only the last paragraph and keep everything before it exactly as written.",
    ),
    "academic": (
        "Rewrite the passage in a formal academic style.",
        "Make the passage sound like it belongs in a scholarly journal article.",
        "Revise the passage with precise, discipline-appropriate vocabulary and a measured academic voice.",
        "Rewrite the passage for an academic audience, hedging claims where appropriate.",
        "Elevate the passage to the register of a research paper without adding new claims.",
    ),
    "simplify": (
        "Simplify the passage for general readers with no background in the topic.",
        "Rewrite the passage in plain language that a teenager could follow.",
        "Replace jargon and complex sentences in the passage with simpler wording.",
        "Explain the same content in simple terms, using short sentences.",
        "Rewrite the passage for a general audience, keeping it accurate but accessible.",
    ),
    "transitions": (
        "Add smooth transitions between the sentences and ideas of the passage.",
        "Improve the cohesion of the passage by adding connecting phrases between its points.",
        "Revise the passage so each sentence connects naturally to the next.",
        "Insert transitional wording where the passage jumps between ideas, changing little else.",
    ),
    "paraphrase": (
        "Paraphrase the passage completely, using different wording and sentence structures.",
        "Rewrite the passage from scratch in your own words, keeping the same meaning.",
        "Rephrase every sentence of the passage so that almost no original phrasing remains.",
        "Restate the passage's content in a fresh voice, changing both vocabulary and syntax.",
    ),
}

PROMPTS: tuple[Prompt, ...] = tuple(
    Prompt(f"{cat}-{i}", cat, body + SUFFIX) for cat, bodies in _BODIES.items() for i, body in enumerate(bodies, 1)
)


def prompt_split(prompt_id: str) -> str:
    """Deterministic 'train' or 'test' by prompt id, so reruns and every consumer agree."""
    x = int(hashlib.sha1(prompt_id.encode()).hexdigest()[:8], 16) / 0xFFFFFFFF
    return "test" if x < TEST_FRACTION else "train"


def prompts_for(passage_split: str) -> tuple[Prompt, ...]:
    """Prompts allowed on a passage: held-out prompts only ever touch test passages."""
    if passage_split == "test":
        return PROMPTS
    return tuple(p for p in PROMPTS if prompt_split(p.prompt_id) == "train")


# Mirror flow (Emi & Spero 2024): the writer sees only this description, never the original passage.
DESCRIBE = (
    "Describe the following passage so that another writer could produce a new passage of the same kind without "
    "seeing it. State: the language, the genre or text type, the topic, the key points in order, the tone, and the "
    "approximate length. Do not quote the passage and do not copy distinctive phrases. Reply in English with the "
    "description only.\n\nPassage:\n"
)

WRITE = (
    "Write a new passage that matches the description below. Write it in {language}, in the genre the description "
    "names, about {length} long. Return only the passage, with no title, preface, or explanation."
    "\n\nDescription:\n{description}"
)

LANGUAGE_NAMES = {"en": "English", "ja": "Japanese", "zh": "Chinese", "ko": "Korean"}


def describe_message(text: str) -> str:
    return DESCRIBE + text


def write_message(description: str, lang: str, n_chars: int) -> str:
    # Length comes from metadata of the human passage, not from its text.
    length = f"{round(n_chars / 5)} words" if lang == "en" else f"{n_chars} characters"
    return WRITE.format(language=LANGUAGE_NAMES[lang], length=length, description=description)
