"""Build the system prompt from the persona/ markdown files.

This module is persona-agnostic: it reads whatever is in the persona/
directory and assembles a system prompt. To make the bot "you", edit the
markdown files in persona/ (see persona/README.md). No code changes needed.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

# ── Persona tone defaults (overridable at runtime via the admin page) ──────
VALID_LEVELS = {"low", "medium", "high"}

persona_config: dict[str, str] = {}


def _init_persona_config():
    """Load persona tone config from env vars. Called after dotenv is loaded."""
    if not persona_config:
        persona_config.update({
            "friendliness": os.getenv("PERSONA_FRIENDLINESS", "medium").lower(),
            "enthusiasm": os.getenv("PERSONA_ENTHUSIASM", "medium").lower(),
            "verbosity": os.getenv("PERSONA_VERBOSITY", "medium").lower(),
            "humor": os.getenv("PERSONA_HUMOR", "medium").lower(),
            "sharing": os.getenv("PERSONA_SHARING", "medium").lower(),
        })


# Works both locally (backend/ -> ../persona) and in Docker (app/ -> persona/)
_local = Path(__file__).parent.parent / "persona"
_docker = Path(__file__).parent / "persona"
PERSONA_DIR = _local if _local.exists() else _docker


# Order matters for coherence: identity first, then the rest.
# Add or remove files here to change what goes into the system prompt.
FILE_ORDER = [
    "bio.md",
    "work.md",
    "projects.md",
    "interests.md",
    "opinions.md",
    "style.md",
    "stories.md",
]


def _load_system_preamble() -> str:
    """Load the system preamble from persona-system.md."""
    path = PERSONA_DIR / "persona-system.md"
    if path.exists():
        return path.read_text(encoding="utf-8")
    raise FileNotFoundError(f"Missing {path}")


def _load_tone_instructions() -> dict[str, dict[str, str]]:
    """Parse persona-tone.md into {trait: {level: instruction}} dict."""
    path = PERSONA_DIR / "persona-tone.md"
    if not path.exists():
        return {}

    text = path.read_text(encoding="utf-8")
    instructions: dict[str, dict[str, str]] = {}
    current_trait = None

    for line in text.splitlines():
        # Section header: ## trait_name
        header = re.match(r"^## (\w+)", line)
        if header:
            current_trait = header.group(1)
            instructions[current_trait] = {"low": "", "medium": "", "high": ""}
            continue

        if current_trait is None:
            continue

        # Level line: - level: instruction text
        level_match = re.match(r"^- (low|medium|high):\s*(.*)", line)
        if level_match:
            level = level_match.group(1)
            instruction = level_match.group(2).strip()
            instructions[current_trait][level] = instruction

    return instructions


def _build_tone_block() -> str:
    """Generate tone instructions from the current persona_config."""
    tone_instructions = _load_tone_instructions()
    lines = []
    for trait, level in persona_config.items():
        level = level if level in VALID_LEVELS else "medium"
        instruction = tone_instructions.get(trait, {}).get(level, "")
        if instruction:
            lines.append(f"- {instruction}")
    if not lines:
        return ""
    return "\n\nTONE ADJUSTMENTS:\n" + "\n".join(lines) + "\n"


def get_tone_block() -> str:
    """Public accessor for the tone block."""
    _init_persona_config()
    return _build_tone_block()


def build_system_prompt() -> str:
    """Read all persona files and assemble the system prompt."""
    _init_persona_config()
    preamble = _load_system_preamble()

    sections = []
    for filename in FILE_ORDER:
        filepath = PERSONA_DIR / filename
        if filepath.exists():
            content = filepath.read_text(encoding="utf-8")
            sections.append(content)

    knowledge = "\n\n---\n\n".join(sections)
    tone_block = _build_tone_block()
    # Place tone adjustments AFTER the knowledge base so they have maximum influence
    prompt = preamble + "\n\n" + knowledge
    if tone_block:
        prompt += "\n\n" + "=" * 40
        prompt += tone_block
        prompt += "\nREMINDER: The tone adjustments above are MANDATORY. Follow them for every response."
        prompt += "\n" + "=" * 40
    return prompt


# Cache the prompt at module level
_system_prompt = None


def get_system_prompt() -> str:
    """Get the cached system prompt (built once at startup)."""
    global _system_prompt
    if _system_prompt is None:
        _system_prompt = build_system_prompt()
    return _system_prompt


def reload_system_prompt() -> str:
    """Force a rebuild (used after tone edits)."""
    global _system_prompt
    _system_prompt = build_system_prompt()
    return _system_prompt
