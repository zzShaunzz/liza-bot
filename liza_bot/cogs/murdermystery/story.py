"""AI-written narration and dialogue, with scripted backups if the AI is unavailable.

The AI is never told who the murderer is, so it cannot give the answer away.
"""
import json
import logging
import os
import random
import re

from cogs.openrouter import AIError, chat

from .banter import (AGREEING, ANSWERS, CLUE_REASONS, COMEBACKS, DEFENCES, OPENERS, PIVOTS, QUESTIONS,
                     REACTIONS, REASONS, SHRUGS, THOUGHTS, TOPICS)
from .cast import CHARACTERS, FEATURES, FEMALE, NAMES, pronouns
from .tells import keep_to_the_plan, quiet_unless_spoken_to

log = logging.getLogger("story")

FAMILIES = sorted({c[4] for c in CHARACTERS})
ITEMS = [label for feature in FEATURES.values() for _, label in feature["options"]]


def readable(text):
    """False for keyboard mashing, shouting and half-finished lines."""
    start = text.lstrip("\"'*( ")
    return bool(start) and (start[0].isupper() or start[0].isdigit()) \
        and text.rstrip("\"')* ")[-1:] in (".", "!", "?", "…") \
        and not re.search(r"(.)\1{3,}", text) \
        and len(re.findall(r"\b[A-Z]{3,}\b", text)) < 2 \
        and not re.search(r"[bcdfghjklmnpqrstvwxz]{6,}", text, re.IGNORECASE)


def usable(lines, plan, required):
    """The lines worth showing, or None if the conversation should be thrown out."""
    good = [(n, t) for n, t in lines if readable(t)]
    if len(good) < 4 or len(lines) - len(good) > 1:
        return None
    if plan is None:                      # small talk shouldn't be a list of everyone's items
        if sum(any(item in t.lower() for item in ITEMS) for _, t in good) >= 3:
            return None
        return good
    said = [(a, t) for a, t in plan if any(n == a and t in line for n, line in good)]
    if len(said) < len(plan) - 1 or any(pair not in said for pair in required):
        return None
    where = [next(i for i, (n, line) in enumerate(good) if n == a and t in line) for a, t in said]
    if where != sorted(where):            # who speaks first matters for some tells
        return None
    return good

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
- Every line must be short and sound like that character. No emojis, no markdown.
- Write plain, everyday English in complete sentences, spelled and punctuated correctly. No keyboard
  mashing, no ALL CAPS, no dashes, and no private slang or in-jokes."""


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
        """
        lines = []
        names = {n.lower(): n for n in speakers}
        for raw in (text or "").splitlines():
            row = re.sub(r"<a?:\w+:\d+>|:\w+:|\*\*|__", "", raw)
            row = re.sub(r"^\s*(?:\d+[.)]|[-*•>])\s*", "", row)
            name, sep, said = row.partition(":")
            name = names.get(re.sub(r"\(.*?\)", "", name).strip(" *_-\u200b").lower())
            said = said.strip(" *_\"\u200b")
            if sep and name and said:
                said = re.sub(r"\s*\[[^\]]*\]", "", said).replace(" — ", ", ").replace("—", ", ")
                lines.append((name, said[:220]))
        return lines

    async def discussion(self, speakers, context, plan=None, event=None, facts=None, required=(), quiet=None,
                         guarded=None, question=None):
        """Return a back-and-forth conversation as [(name, line)].

        plan is None before the first murder. Afterwards it lists the accusations to include,
        as [(accuser, accused)]. required are the ones that must not be left out.
        event is ("murdered" | "saved" | "voted_out" | "stalemate", name).
        """
        count = max(len(speakers), 6)
        note = f"{quiet} is silent unless the line right before says {quiet}'s name.\n" if quiet else ""
        if guarded:
            note += (f"{guarded} only casts suspicion where listed above, and otherwise never blames or "
                     "points at anyone.\n")
        if question:
            asker, answer = question
            note += (f"Near the end {asker} asks Jill who she thinks did it, and Jill " +
                     (f"answers that she suspects {answer}.\n" if answer else
                      "shrugs it off: she has no opinion and names nobody.\n"))
        if plan is None:
            task = ("Nobody has died yet. Do not mention murder, deaths, suspects, clues or anyone's belongings. "
                    f"They catch up, tease each other and make plans. Tonight's main topic: {self._fresh(AI_TOPICS)}. "
                    "Drift naturally to a second topic partway through.")
        else:
            listed = "\n".join(f"{i}. {a} accuses {t}" for i, (a, t) in enumerate(plan, 1))
            task = ("They are shaken and arguing about who did it, like real people: feelings, alibis, how "
                    "someone is acting, old family habits, siblings defending or teasing each other.\n"
                    "Exactly these accusations happen, in this order, each in the accuser's own line, naming "
                    f"the accused:\n{listed}\nNobody else accuses or casts suspicion on anyone. Others react, "
                    "defend themselves, worry or joke. Mention a clue or item at most twice.")
        openers = [k[4:] for k in self.used if k.startswith("ai: ")][-12:]
        avoid = "\nThese were used in earlier games, so write something clearly different:\n" + \
            "\n".join(f"- {o}" for o in openers) if openers else ""
        prompt = (
            f"{context}\n\n{task}\n{note}Write ONE connected conversation of {count} lines between: "
            f"{', '.join(speakers)}. Each line directly answers or reacts to the line right before it. "
            "This is a brand-new conversation: the first line must not answer anything said earlier. "
            "Finish it properly: the last line wraps things up and leaves no question or challenge hanging. "
            "Max 18 words per line. Only use someone's name when they just spoke or are being talked about."
            f"{avoid}\nFormat exactly, one per line, nothing else:\nName: what they say"
        )
        for attempt in (1, 2):
            text = await self._ask(prompt)
            if not text:
                break                           # no answer at all: asking again would only use up the limit
            lines = self.parse(text, speakers)
            if guarded:
                lines = keep_to_the_plan(lines, guarded, plan)
            lines = usable(quiet_unless_spoken_to(lines, quiet), plan, required)
            if lines:
                for _, said in lines[:3]:
                    self._remember(f"ai: {said}")
                return lines[:count + 3]
            log.warning("Unusable AI conversation (try %d): %r", attempt, text[:300])
        log.warning("Using the backup dialogue for this conversation")
        return self.backup(speakers, plan, event, facts, quiet, question)

    def backup(self, speakers, plan=None, event=None, facts=None, quiet=None, question=None):
        """A conversation with no AI, built from pieces that haven't been used recently."""
        unheard = random.sample(speakers, len(speakers))
        lines = []

        def say(name, text):
            lines.append((name, text))
            if name in unheard:
                unheard.remove(name)

        def bystander(*not_these):
            last = lines[-1][0] if lines else None
            return next((n for n in unheard if n not in not_these and n != last), None) or \
                random.choice([n for n in speakers if n not in not_these and n != last] or speakers)

        def play(scenes, victim=None):
            """Cast one written scene, preferring people who haven't spoken. Role "v" is the victim."""
            fits = [sc for sc in scenes
                    if ({who for who, _ in sc} & set(NAMES)) <= set(speakers)
                    and len({who for who, _ in sc}) <= len(speakers)]
            if not fits:
                return
            scene = self._fresh(fits, key=lambda sc: sc[0][1])
            cast = {who: who for who, _ in scene if who in NAMES}
            if victim in speakers and any(who == "v" for who, _ in scene):
                cast["v"] = victim
            roles = list(dict.fromkeys(who for who, _ in scene if who not in cast))
            pool = [n for n in unheard if n not in cast.values() and n != victim]
            pool += random.sample([n for n in speakers if n not in pool and n not in cast.values()],
                                  len([n for n in speakers if n not in pool and n not in cast.values()]))
            cast.update(zip(roles, pool))
            words = {f"v_{form}": word for form, word in pronouns(victim).items()}
            for who, text in scene:
                say(cast[who], text.format(**{**words, "v": victim, **cast}))

        if plan is None:                        # before any murder: three topics, four lines each
            for round_number in range(3):
                unused = sorted(TOPICS, key=lambda t: random.random())
                topic = self._fresh(unused, key=lambda t: f"topic: {t}")
                people = random.sample(unheard, min(3, len(unheard)))
                others = [n for n in speakers if n not in people]
                people += random.sample(others, min(3 - len(people), len(others)))
                if len(people) < 3:
                    break
                cast = dict(zip("abc", people))
                for part, role in enumerate("abca"):
                    line = self._fresh(TOPICS[topic][part]).format(**cast)
                    if part == 0 and round_number:
                        line = random.choice(PIVOTS) + line
                    say(cast[role], line)
            return quiet_unless_spoken_to(lines, quiet)

        if event:
            kind, victim = event
            if kind == "saved" and victim in speakers:
                play(REACTIONS["saved"], victim)
            else:
                play(REACTIONS.get(kind) or REACTIONS["stalemate"], victim)

        accused_already = set()
        queue = list(plan)
        if question and question[1]:                # Jill's answer is her accusation, said when asked
            queue.remove(("Jill", question[1]))
        answered = None                          # who has just been accused and not yet replied
        while queue:
            a, t = queue.pop(0)
            if answered == a:                    # reply and accuse in one breath
                say(a, self._fresh(COMEBACKS).format(a=lines[-1][0], t=t) if t != lines[-1][0]
                    else self._fresh(DEFENCES).format(a=t) + " " + f"It's you I'm worried about, {t}.")
            else:
                opener = self._fresh(AGREEING if t in accused_already else OPENERS)
                matches = facts and facts.get("people", {}).get(t, {}).get("has_clue")
                if matches and random.random() < 0.4:
                    reason = self._fresh(CLUE_REASONS).format(clue=facts["clue"])
                else:
                    reason = self._fresh(REASONS)
                text = opener.format(t=t) + reason
                if opener.rstrip().endswith((".", "!", "?")) or text[0].islower():
                    text = text[0].upper() + text[1:]
                say(a, text)
            accused_already.add(t)
            answered = None
            if queue and queue[0][0] == t:
                answered = t
            else:
                say(t, self._fresh(DEFENCES).format(a=a))
                if random.random() < 0.6:
                    say(bystander(a, t), self._fresh(THOUGHTS))
        while len(lines) < 7:
            say(bystander(), self._fresh(THOUGHTS))
        if question:
            asker, answer = question
            say(asker, self._fresh(QUESTIONS))
            say("Jill", self._fresh(ANSWERS).format(t=answer) if answer else self._fresh(SHRUGS).format(a=asker))
        return quiet_unless_spoken_to(lines, quiet)


AI_TOPICS = [
    "who has to sleep on the floor", "an embarrassing childhood story", "what to cook at midnight",
    "which movie to watch", "school drama", "a family group chat incident", "who cheats at card games",
    "plans for the next holiday", "who has the worst music taste",
    "a dare that went wrong last time", "grandma's house rules",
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
