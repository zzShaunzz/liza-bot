"""AI-written narration and dialogue, with scripted backups if the AI is unavailable.

The AI is never told who the murderer is, so it cannot give the answer away.
"""
import json
import logging
import os
import random
import re

from cogs.openrouter import AIError, chat

from .banter import (ACCUSES, AGREE, BANTER, CLUE_ACCUSE, CLUE_DEFEND_ALONE, CLUE_DEFEND_SHARED,
                     CLUE_FOLLOW, CLUE_NOBODY, REACTIONS, SUSPECT)
from .cast import CHARACTERS, FEMALE, NAMES, pronouns

log = logging.getLogger("story")

FAMILIES = sorted({c[4] for c in CHARACTERS})

MODEL = os.getenv("CLAUDE_MODEL", "claude-haiku-5-5")

CAST_SHEET = "\n".join(
    f"- {n} ({'female, she/her' if n in FEMALE else 'male, he/him'}): {traits}. Age {age}, {family} family, {role}."
    for n, _, traits, age, family, role in CHARACTERS
)

SYSTEM = f"""You write a light, comedic whodunit party game for a Discord server, in the spirit of Clue.
All the characters are cousins at a family gathering:
{CAST_SHEET}

Rules:
- Keep it cartoonish and all-ages: no blood, gore, weapons used realistically, or romance.
- Never state or decide who the murderer is. You do not know.
- Only use facts given to you. Do not invent new physical evidence.
- Get genders right: he/him for the boys, she/her for the girls. Never call a named cousin "they" or "them".
- Every line must be short and sound like that character. No emojis, no markdown."""


class Story:
    def __init__(self, client=None):
        if client is None and os.getenv("ANTHROPIC_API_KEY"):
            from anthropic import AsyncAnthropic
            client = AsyncAnthropic(timeout=20.0, max_retries=1)
        self.client = client
        self.use_openrouter = True
        self.memory_path = os.path.join(os.getenv("DATA_DIR", "."), "murdermystery_dialogue.json")
        self.used = self._load_used()       # what has been said before, oldest first

    def _load_used(self):
        try:
            with open(self.memory_path, encoding="utf-8") as f:
                return [str(x) for x in json.load(f)]
        except (OSError, ValueError, TypeError):
            return []

    def _remember(self, key):
        if key in self.used:
            self.used.remove(key)
        self.used.append(key)
        del self.used[:-400]
        try:
            with open(self.memory_path, "w", encoding="utf-8") as f:
                json.dump(self.used, f)
        except OSError:
            log.warning("Could not save which lines have been used")

    def _fresh(self, options, key=str):
        """Pick something that hasn't been used, or else the one used longest ago."""
        def age(option):
            k = key(option)
            return self.used.index(k) if k in self.used else -1

        random_order = random.sample(options, len(options))
        choice = min(random_order, key=age)
        self._remember(key(choice))
        return choice

    async def _ask_openrouter(self, prompt):
        """Uses the same keys and models as the rest of the bot."""
        try:
            return await chat(
                [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}],
                timeout=30.0, deadline=60.0, max_tokens=2500,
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

    def title(self, taken=()):
        """A name for this game that no logged or recent game has had."""
        names = [f"The {adjective} {noun}" for adjective in ADJECTIVES for noun in MYSTERIES]
        unused = [n for n in names if n not in taken and f"title: {n}" not in self.used]
        choice = random.choice(unused or names)
        self._remember(f"title: {choice}")
        return choice

    async def intro(self):
        setting = random.choice([
            "a rainy lake house", "a backyard cookout during a blackout", "a mountain cabin in a snowstorm",
            "a late-night sleepover at grandma's huge house", "a beach house during a storm",
        ])
        text = await self._ask(
            f"Write a 2-sentence intro, under 40 words in total. Setting: {setting}. All ten cousins gather there, "
            "and end on a hint that something is about to go wrong. Call them \"the cousins\": "
            "do not list any names or family names."
        )
        if text:                                    # never longer than 2 short sentences
            parts = re.split(r"(?<=[.!?])\s+", " ".join(text.split()))
            text = " ".join(parts[:2])
            if len(text) > 280 or any(family in text for family in FAMILIES):   # it tends to garble the list
                text = None
        text = text or (
            f"The cousins have all gathered at {setting}, and the snacks are out. "
            "Then the lights flicker, and someone in the room smiles a little too long."
        )
        return text[:1500]

    async def murder(self, victim, setting):
        """Scripted on purpose: free AI accounts have a small daily limit, saved for the conversations."""
        return f"{victim} {self._fresh(DEATHS)}. The room goes very, very quiet."

    async def rescue(self, victim):
        return f"{victim} {self._fresh(RESCUES).format(**pronouns(victim))}."

    @staticmethod
    def parse(text, speakers):
        """Read "Name: line" rows, forgiving numbering, bullets, emoji codes and bold names.

        A line tagged [suspects: Name] comes back as (speaker, line, name); the tag is never shown.
        """
        lines = []
        names = {n.lower(): n for n in speakers}
        for raw in (text or "").splitlines():
            row = re.sub(r"<a?:\w+:\d+>|:\w+:|\*\*|__", "", raw)
            row = re.sub(r"^\s*(?:\d+[.)]|[-*•>])\s*", "", row)
            name, sep, said = row.partition(":")
            name = names.get(re.sub(r"\(.*?\)", "", name).strip(" *_-\u200b").lower())
            tag = re.search(r"\[\s*suspects?\s*:?\s*([A-Za-z]+)[^\]]*\]?", said, re.IGNORECASE)
            if tag:
                said = said[:tag.start()] + said[tag.end():]
            said = said.strip(" *_\"\u200b")
            if sep and name and said:
                target = names.get(tag.group(1).lower()) if tag else None
                lines.append((name, said[:220], target) if target and target != name else (name, said[:220]))
        return lines

    async def discussion(self, speakers, context, suspects_by_speaker=None, event=None, facts=None):
        """Return a back-and-forth conversation as [(name, line)].

        suspects_by_speaker is None before the first murder.
        event is ("murdered" | "voted_out" | "stalemate", name) so the scripted backup can react to it.
        """
        count = max(len(speakers), 6)
        if suspects_by_speaker is None:
            task = ("Nobody has died yet. Do not mention murder, deaths or suspects. They catch up, tease "
                    f"each other and make plans. Tonight's main topic: {self._fresh(TOPICS)}. "
                    "Drift naturally to a second topic partway through.")
        else:
            task = ("They are shaken and arguing about who did it. This must feel like real people, not a list "
                    "of evidence: feelings, alibis, how someone is acting, old family habits, siblings "
                    "defending or ratting out each other, someone changing their mind. At most one line in "
                    "three may mention a clue or an item. Never list all the clues. Whenever a line accuses or "
                    "casts suspicion on a specific cousin, end that line with [suspects: TheirName]. At least "
                    "three lines should do this.")
        openers = [k[4:] for k in self.used if k.startswith("ai: ")][-12:]
        avoid = "\nThese were used in earlier games, so write something clearly different:\n" + \
            "\n".join(f"- {o}" for o in openers) if openers else ""
        prompt = (
            f"{context}\n\n{task}\nWrite ONE connected conversation of {count} lines between: "
            f"{', '.join(speakers)}. Each line directly answers or reacts to the line right before it. "
            "This is a brand-new conversation: the first line must not answer anything said earlier. "
            "Finish it properly: the last line wraps things up and leaves no question or challenge hanging. "
            "Include questions that get answered, and let two or three people go back and forth before "
            "someone new jumps in. Max 18 words per line. Only use someone's name when they just spoke "
            f"or are being talked about.{avoid}\n"
            "Format exactly, one per line, nothing else:\nName: what they say"
        )
        for attempt in (1, 2):
            text = await self._ask(prompt)
            if not text:
                break                           # no answer at all: asking again would only use up the limit
            lines = self.parse(text, speakers)
            if len(lines) >= 4:
                for line in lines[:3]:
                    self._remember(f"ai: {line[1]}")
                return lines[:count + 2]
            log.warning("Unusable AI conversation (try %d): %r", attempt, text[:300])
        log.warning("Using the backup dialogue for this conversation")
        return self._scripted(speakers, suspects_by_speaker, event, facts)

    def backup(self, speakers, suspects_by_speaker=None, event=None, facts=None):
        """A conversation with no AI, for when it is unavailable or too slow."""
        return self._scripted(speakers, suspects_by_speaker, event, facts)

    def _scripted(self, speakers, suspects, event=None, facts=None):
        """Backup conversation, stitched from scenes that haven't been used recently."""
        unheard = random.sample(speakers, len(speakers))
        lines = []
        gone = event[1] if event else None
        words = {f"v_{form}": word for form, word in pronouns(gone).items()}    # {v_he}, {v_him}, {v_his}

        def play(scenes, victim=None, **extra):
            """Cast one scene, preferring people who haven't spoken yet. Role "v" is the victim."""
            fits = []
            for scene in scenes:
                roles = {who for who, _ in scene}
                fixed = roles & set(NAMES)
                if fixed <= set(speakers) and len(roles) <= len(speakers):
                    fits.append(scene)
            if not fits:
                return
            scene = self._fresh(fits, key=lambda sc: sc[0][1])
            cast = {who: who for who, _ in scene if who in NAMES}
            if victim:
                cast["v"] = victim
            open_roles = list(dict.fromkeys(who for who, _ in scene if who not in cast))
            last = lines[-1][0] if lines else None
            extra.setdefault("v", victim)
            pool = [n for n in unheard if n not in cast.values()]
            pool += sorted((n for n in speakers if n not in pool and n not in cast.values()),
                           key=lambda n: (n == last, random.random()))
            cast.update(zip(open_roles, pool))
            marks = ACCUSES.get(scene[0][1], {})
            for number, (who, text) in enumerate(scene):
                name = cast[who]
                target = marks.get(number)
                target = cast.get(target, target)
                said = text.format(**{**words, **extra, **cast})
                lines.append((name, said, target) if target in speakers and target != name else (name, said))
                if name in unheard:
                    unheard.remove(name)

        if suspects is None:                    # before any murder
            while len(lines) < 9 and unheard:
                before = len(lines)
                play(BANTER)
                if len(lines) == before:
                    break
            if unheard and lines and len(lines) < 12:
                lines.append((unheard[0], self._fresh(AGREE).format(p=lines[-1][0])))
            return lines

        if event:
            kind, victim = event
            if kind == "saved" and victim in speakers:
                play(REACTIONS["saved"], victim=victim)
            else:
                play(REACTIONS.get(kind) or REACTIONS["stalemate"], v=victim)
        play(SUSPECT)
        if facts and facts.get("clue"):
            self._clue_exchange(lines, speakers, unheard, facts)
        if len(lines) < 9:
            play(SUSPECT)
        return lines

    def _clue_exchange(self, lines, speakers, unheard, facts):
        clue = facts["clue"]
        holders = [n for n in speakers if facts.get("people", {}).get(n, {}).get("has_clue")]
        order = unheard + random.sample([n for n in speakers if n not in unheard], len(speakers) - len(unheard))
        if not holders:
            lines.append((order[0], self._fresh(CLUE_NOBODY).format(clue=clue)))
            return
        b = random.choice(holders)
        others = [n for n in order if n != b]
        a, c = others[0], others[1 % len(others)]
        o = next((n for n in holders if n not in (a, b)), None)
        defence = self._fresh(CLUE_DEFEND_SHARED if o else CLUE_DEFEND_ALONE)
        for name, text in ((a, self._fresh(CLUE_ACCUSE)), (b, defence), (c, self._fresh(CLUE_FOLLOW))):
            said = text.format(a=a, b=b, o=o, clue=clue)
            lines.append((name, said, b) if name == a and a != b else (name, said))
            if name in unheard:
                unheard.remove(name)


TOPICS = [
    "who has to sleep on the floor", "an embarrassing childhood story", "what to cook at midnight",
    "which movie to watch", "school drama", "a family group chat incident", "who cheats at card games",
    "a ridiculous would-you-rather", "plans for the next holiday", "who has the worst music taste",
    "a dare that went wrong last time", "grandma's house rules", "who would survive a zombie movie",
    "a missing charger", "someone's new hobby",
]

RESCUES = [
    "was about to be flattened by a falling bookshelf when someone yanked {him} clear",
    "reached for a suspiciously fizzy soda, and it was slapped away just in time",
    "was getting wrapped up in fairy lights when someone snipped {him} free",
    "stepped toward a booby-trapped staircase and was pulled back by the collar",
    "heard footsteps behind {him}, then a shout, and the attacker fled into the dark",
]

ADJECTIVES = [
    "Soggy", "Midnight", "Sticky", "Vanishing", "Suspicious", "Frozen", "Crooked", "Whispering", "Missing",
    "Crunchy", "Flickering", "Forbidden", "Spicy", "Haunted", "Sneaky", "Tangled", "Fizzy", "Silent",
    "Stormy", "Cursed", "Glittery", "Rusty", "Sleepy", "Howling",
]
MYSTERIES = [
    "Lumpia Affair", "Marshmallow Incident", "Karaoke Conspiracy", "Blanket Fort Betrayal", "Snack Heist",
    "Board Game Feud", "Flashlight Enigma", "Slipper Scandal", "Rice Cooker Riddle", "Couch Cushion Caper",
    "Sleepover Secret", "Porch Light Puzzle", "Charades Cover-Up", "Cocoa Catastrophe", "Charger Crisis",
    "Group Chat Mystery", "Leftovers Plot", "Pillow Fight Files",
]

DEATHS = [
    "was bonked with a frozen turkey leg beside the fridge",
    "was buried under an avalanche of board games",
    "drank a suspiciously fizzy soda in the hallway and never got up",
    "was wrapped mummy-tight in fairy lights on the porch",
    "took a booby-trapped couch cushion to the face",
    "was flattened by a runaway rice cooker lid in the kitchen",
    "was sealed inside the sleeping bag closet, far too well",
    "slipped on a perfectly placed trail of marshmallows",
    "was swallowed whole by the recliner",
    "got pelted senseless by the karaoke machine's confetti cannon",
    "was found face-down in a tub of melting ice cream",
    "was knocked out by a flying slipper of unknown origin",
]
