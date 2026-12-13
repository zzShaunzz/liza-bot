"""AI-written narration and dialogue, with scripted backups if the AI is unavailable.

The AI is never told who the murderer is, so it cannot give the answer away.
"""
import logging
import os
import random

from cogs.openrouter import AIError, chat

from .cast import CHARACTERS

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
        """Uses the same keys and models as the rest of the bot."""
        try:
            return await chat(
                [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}],
                timeout=15.0, deadline=25.0, max_tokens=1500,
            )
        except AIError as e:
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
        """Return a back-and-forth conversation as [(name, line)].

        suspects_by_speaker is None before the first murder.
        """
        count = max(len(speakers), 6)
        task = (
            "Nobody has died yet. Do not mention murder, deaths or suspects. They banter, tease "
            "and make small plans together."
            if suspects_by_speaker is None else
            "They argue about who did it. Someone makes a point or accusation, that person answers it, "
            "others take sides, push back or change their minds. Siblings stick up for or rat out each other. "
            "Mention a clue or belonging only when it fits what was just said; never list the clues."
        )
        text = await self._ask(
            f"{context}\n\n{task}\nWrite ONE connected conversation of {count} lines between: "
            f"{', '.join(speakers)}. Everyone speaks at least once; some may speak twice. Every line after "
            "the first must directly answer or react to an earlier line, often using that person's name. "
            "Include questions that get answered. Max 18 words per line.\n"
            "Format exactly, one per line, nothing else:\nName: what they say"
        )
        lines = []
        for raw in (text or "").splitlines():
            name, sep, said = raw.partition(":")
            name = name.strip(" *_-")
            said = said.strip(" *_\"")
            if sep and name in speakers and said:
                lines.append((name, said[:220]))
        if len(lines) >= 4:
            return lines[:count + 2]
        return self._scripted(speakers, suspects_by_speaker)

    @staticmethod
    def _scripted(speakers, suspects):
        """Backup conversation: each line answers the one before it."""
        waiting = random.sample(speakers, len(speakers))
        first = waiting.pop()
        if suspects is None:
            lines = [(first, CHATTER[first])]
            while waiting:
                name = waiting.pop()
                lines.append((name, REPLY[name].format(lines[-1][0])))
            return lines

        def accuse(name):
            target = suspects.get(name) or random.choice([n for n in speakers if n != name])
            return (name, ACCUSE[name].format(target)), target

        line, target = accuse(first)
        lines, accuser = [line], first
        while waiting:
            if target in waiting:               # the accused answers back
                waiting.remove(target)
                lines.append((target, DEFEND[target].format(accuser)))
                if waiting:                     # someone weighs in
                    name = waiting.pop()
                    lines.append((name, SIDE[name].format(target)))
            if waiting:                         # a new theory
                accuser = waiting.pop()
                line, target = accuse(accuser)
                lines.append(line)
        return lines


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

REPLY = {
    "Shaun": "I'm with you, {}. Just tell me where you need me.",
    "Addison": "Aw, {}, I love that. Can I help?",
    "Dylan": "Nope, {}, we're doing it my way. Trust me.",
    "Jill": "Wait, {}, what made you say that?",
    "Kate": "{}, that was almost funny. Keep practicing.",
    "Gabe": "Fine, {}, but somebody has to clean up after.",
    "Aiden": "Ooh, {}, what if we made it a game?",
    "Vivian": "Okay, {}, but let's not break anything tonight.",
    "Ella": "Um, {}, can I be on your team?",
    "Nico": "{}, I'll trade you one snack for that opinion.",
}

DEFEND = {
    "Shaun": "Me, {}? I was checking on everyone, I swear.",
    "Addison": "Oh no, {}, I'd never! Ask me anything.",
    "Dylan": "Bold words, {}. Where's your proof?",
    "Jill": "Interesting, {}. You picked me awfully fast.",
    "Kate": "{}, if it were me, you'd never know.",
    "Gabe": "I've got nothing to hide, {}. Check my stuff.",
    "Aiden": "That's not fair, {}. Hear my side first.",
    "Vivian": "Breathe, {}. Look at the clues again.",
    "Ella": "But {}... I was hiding the whole time.",
    "Nico": "{}, I was busy. The fridge can confirm.",
}

SIDE = {
    "Shaun": "I want to believe {}, but stay close to me.",
    "Addison": "{} sounds honest to me... I think?",
    "Dylan": "Nah, {} is talking too much. Suspicious.",
    "Jill": "{} didn't actually answer the question, though.",
    "Kate": "{}, that alibi has more holes than my socks.",
    "Gabe": "Let {} be until the clues line up.",
    "Aiden": "Give {} a chance. We could be wrong.",
    "Vivian": "Let's compare {}'s things with the clues, calmly.",
    "Ella": "{}'s ears go red when nervous. Just saying.",
    "Nico": "I trust {} exactly one cookie's worth.",
}
