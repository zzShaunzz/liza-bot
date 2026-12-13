"""AI-written narration and dialogue, with scripted backups if the AI is unavailable.

The AI is never told who the murderer is, so it cannot give the answer away.
"""
import logging
import os
import random

import httpx

from .cast import CHARACTERS, NAMES

log = logging.getLogger("story")

MODEL = os.getenv("CLAUDE_MODEL", "claude-haiku-5-5")

CAST_SHEET = "\n".join(
    f"- {n}: {traits}. Age {age}, {family} family, {role}."
    for n, _, traits, age, family, role in CHARACTERS
)

SYSTEM = f"""You write a light, comedic whodunit party game for a Discord server, in the spirit of Clue.
All the characters are cousins at a family gathering:
{CAST_SHEET}

Rules:
- Keep it cartoonish and all-ages: no blood, gore, weapons used realistically, or romance.
- Never state or decide who the murderer is. You do not know.
- Only use facts given to you. Do not invent new physical evidence.
- Every line must be short and sound like that character. No emojis, no markdown."""


class Story:
    def __init__(self, client=None):
        if client is None and os.getenv("ANTHROPIC_API_KEY"):
            from anthropic import AsyncAnthropic
            client = AsyncAnthropic(timeout=20.0, max_retries=1)
        self.client = client
        self.use_openrouter = True

    async def _ask_openrouter(self, prompt):
        """Uses the same keys and MODEL as the rest of the bot."""
        keys = [k for i in range(1, 8) if (k := os.getenv(f"OPENROUTER_API_KEY_{i}"))]
        for key in random.sample(keys, len(keys))[:2]:
            try:
                async with httpx.AsyncClient(timeout=15.0) as http:
                    reply = await http.post(
                        "https://openrouter.ai/api/v1/chat/completions",
                        headers={"Authorization": f"Bearer {key}"},
                        json={
                            "model": os.getenv("MODEL", "meta-llama/llama-3.3-70b-instruct:free"),
                            "messages": [{"role": "system", "content": SYSTEM},
                                         {"role": "user", "content": prompt}],
                            "max_tokens": 700,
                        },
                    )
                    reply.raise_for_status()
                    text = (reply.json()["choices"][0]["message"]["content"] or "").strip()
                    if text:
                        return text
            except Exception as e:
                log.warning("OpenRouter request failed: %s", e)
        return None

    async def _ask(self, prompt):
        if self.client is None:
            return await self._ask_openrouter(prompt) if self.use_openrouter else None
        try:
            reply = await self.client.messages.create(
                model=MODEL,
                max_tokens=3000,
                system=SYSTEM,
                output_config={"effort": "low"},
                messages=[{"role": "user", "content": prompt}],
            )
            if reply.stop_reason == "refusal":
                return None
            text = "".join(b.text for b in reply.content if b.type == "text").strip()
            return text or None
        except Exception:
            log.exception("AI request failed; using scripted text")
            return None

    async def intro(self):
        setting = random.choice([
            "a rainy lake house", "a backyard cookout during a blackout", "a mountain cabin in a snowstorm",
            "a late-night sleepover at grandma's huge house", "a beach house during a storm",
        ])
        text = await self._ask(
            f"Write a 3-sentence intro. Setting: {setting}. All ten cousins gather there, "
            "and end on a hint that something is about to go wrong."
        )
        text = text or (
            f"The cousins have all gathered at {setting}. Snacks are out, the music is loud and nobody "
            "plans on sleeping. Then the lights flicker, and someone in this room smiles a little too long."
        )
        return text[:1500]

    async def murder(self, victim, setting):
        text = await self._ask(
            f"Setting: {setting}\n{victim} has just been eliminated by the unknown murderer. "
            "In 2 sentences, narrate where they were found and the silly, non-gory way it happened. "
            "Do not mention evidence or suspects."
        )
        how = random.choice([
            "was bonked with a frozen turkey leg beside the fridge",
            "was buried alive under an avalanche of board games",
            "drank a suspiciously fizzy soda in the hallway and never got up",
            "was wrapped mummy-tight in fairy lights on the porch",
            "took a booby-trapped cushion to the face in the living room",
        ])
        return (text or f"{victim} {how}. The room goes very, very quiet.")[:900]

    async def discussion(self, speakers, context, suspects_by_speaker=None):
        """Return [(name, line)] with one line for every living character.

        suspects_by_speaker is None before the first murder.
        """
        task = (
            "Nobody has died yet. Do not mention murder, deaths or suspects; just chat in character."
            if suspects_by_speaker is None else
            "They argue about who could have done it, using the clues and each other's listed belongings. "
            "They may defend themselves or a sibling."
        )
        text = await self._ask(
            f"{context}\n\n{task}\nWrite one line (max 20 words) for each of: {', '.join(speakers)}.\n"
            "Format exactly, one per line, nothing else:\nName: what they say"
        )
        lines = {}
        for raw in (text or "").splitlines():
            name, sep, said = raw.partition(":")
            name = name.strip(" *_-")
            said = said.strip(" *_\"")
            if sep and name in speakers and said:
                lines[name] = said[:220]
        order = list(lines) if lines else random.sample(speakers, len(speakers))
        order += [s for s in speakers if s not in order]
        return [(n, lines.get(n) or self._scripted(n, suspects_by_speaker)) for n in order]

    @staticmethod
    def _scripted(name, suspects):
        if suspects is None:
            return CHATTER[name]
        return ACCUSE[name].format(suspects.get(name) or random.choice([n for n in NAMES if n != name]))


CHATTER = {
    "Shaun": "I call the spot by the window. Addison, I saved you one too.",
    "Addison": "This is going to be such a good night, I can feel it!",
    "Dylan": "Okay, I'm picking the game. No votes, it's already decided.",
    "Jill": "Has anyone else noticed that the back door keeps creaking?",
    "Kate": "I brought the snacks AND the personality. You're welcome.",
    "Gabe": "I'll get the fire going. Somebody has to be useful.",
    "Aiden": "What if we do teams? Fair ones, so nobody gets left out.",
    "Vivian": "Phones on the charger before the storm gets worse, please.",
    "Ella": "I made a tiny card house. Please breathe gently.",
    "Nico": "I drank all the milk. I regret nothing.",
}

ACCUSE = {
    "Shaun": "I don't want to blame anyone, but {} has been acting off.",
    "Addison": "Maybe there's a good explanation... right, {}?",
    "Dylan": "It's {}. I'm calling it right now.",
    "Jill": "Compare the clues with what {} is carrying. Just saying.",
    "Kate": "{}, that innocent face is doing way too much work.",
    "Gabe": "We stick to the clues. I want {} to explain themselves.",
    "Aiden": "Let's be fair and hear {} out first.",
    "Vivian": "Everyone calm down. {}, where were you just now?",
    "Ella": "Um... {} was very quiet when the lights went out.",
    "Nico": "My milk says it's {}. My milk is never wrong.",
}
