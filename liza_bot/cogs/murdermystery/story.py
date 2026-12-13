"""AI-written narration and dialogue, with scripted backups if the AI is unavailable.

The AI is never told who the murderer is, so it cannot give the answer away.
"""
import logging
import os
import random
import re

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
                timeout=10.0, deadline=16.0, max_tokens=1500,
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
            f"Write a 2-sentence intro, under 40 words in total. Setting: {setting}. All ten cousins gather there, "
            "and end on a hint that something is about to go wrong."
        )
        if text:                                    # never longer than 2 short sentences
            parts = re.split(r"(?<=[.!?])\s+", " ".join(text.split()))
            text = " ".join(parts[:2])
            if len(text) > 280:
                text = None
        text = text or (
            f"The cousins have all gathered at {setting}, and the snacks are out. "
            "Then the lights flicker, and someone in the room smiles a little too long."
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

    async def discussion(self, speakers, context, suspects_by_speaker=None, event=None, facts=None):
        """Return a back-and-forth conversation as [(name, line)].

        suspects_by_speaker is None before the first murder.
        event is ("murdered" | "voted_out" | "stalemate", name) so the scripted backup can react to it.
        """
        count = max(len(speakers), 6)
        task = (
            "Nobody has died yet. Do not mention murder, deaths or suspects. They banter, tease "
            "and make small plans together."
            if suspects_by_speaker is None else
            "They argue about who did it. Someone makes a point or accusation, that person answers it, "
            "others take sides, push back or change their minds. Siblings stick up for or rat out each other. "
            "Argue about the real evidence: say who has which item, and what a clue does or does not prove. "
            "Someone should be convinced by a point, change their mind, or point at a new suspect because of what was said. "
            "Never list all the clues at once."
        )
        text = await self._ask(
            f"{context}\n\n{task}\nWrite ONE connected conversation of {count} lines between: "
            f"{', '.join(speakers)}. Everyone speaks at least once; some may speak twice. Every line after "
            "the first must directly answer or react to the line right before it. "
            "Include questions that get answered. Max 18 words per line. "
            "Reply to the line right before yours. Only use someone's name when they just spoke to you or about you, "
            "or when you are clearly starting a new topic with them. Never talk to someone who has not spoken yet.\n"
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
        return self._scripted(speakers, suspects_by_speaker, event, facts)

    @staticmethod
    def _scripted(speakers, suspects, event=None, facts=None):
        """Backup conversation, built from small exchanges.

        Every line answers the one right before it, and a name is only used for the person
        who just spoke (or the one being accused), so nobody replies to a line that was not aimed at them.
        """
        pool = random.sample(speakers, len(speakers))
        lines = []

        def add(name, text, **names):
            lines.append((name, text.format(**names)))

        # React to what just happened first.
        if event and len(pool) >= 2:
            kind, victim = event
            a, b = pool.pop(), pool.pop()
            for who, text in random.choice(REACTIONS.get(kind) or REACTIONS["stalemate"]):
                add(a if who == "a" else b, text, a=a, b=b, v=victim)

        if suspects is None:                    # before any murder: friendly banter
            templates = random.sample(BANTER, len(BANTER))
            while len(pool) >= 2:
                fits = [t for t in templates if len({w for w, _ in t}) <= len(pool)]
                template = max(fits[:3], key=lambda t: len({w for w, _ in t}))
                templates.remove(template)
                cast = dict(zip("abc", (pool.pop() for _ in range(len({w for w, _ in template})))))
                for who, text in template:
                    add(cast[who], text, **cast)
            if pool:                            # one person left over: they just agree with the last speaker
                add(pool.pop(), random.choice(AGREE), p=lines[-1][0])
            return lines

        clue = (facts or {}).get("clue")
        total = (facts or {}).get("total", 0)
        people = (facts or {}).get("people", {})

        # With enough people left, tell one short story (about 6 lines) instead of repeating the same exchange.
        if clue and total and len(pool) >= 6:
            return Story._storyline(lines, pool, speakers, suspects, clue, total, people)

        # Small groups: simple exchanges. The clue is only argued about once.
        def has(name):
            return bool(clue) and people.get(name, {}).get("has_clue", False)

        use_clue = bool(clue and total)
        while pool:
            accuser = pool.pop()
            target = (suspects or {}).get(accuser)
            if target not in speakers or target == accuser:
                target = random.choice([n for n in speakers if n != accuser])
            if use_clue and has(target):
                use_clue = False
                holders = [n for n in speakers if has(n) and n not in (accuser, target)]
                other = random.choice(holders) if holders else None
                add(accuser, random.choice(ACCUSE_CLUE), t=target, c=clue)
                add(target, random.choice(DEFEND_SHARED if other else DEFEND_COMMON), a=accuser, c=clue, o=other)
                side = random.choice(SIDE_CLUE)
            else:
                add(accuser, random.choice(ACCUSE_NEXT if lines else ACCUSE_FIRST), t=target)
                add(target, random.choice(DEFEND), a=accuser)
                side = random.choice(SIDE)
            if target in pool:
                pool.remove(target)
            if pool:                                            # a third person answers the accused
                add(pool.pop(), side, p=target, c=clue)
        return lines

    @staticmethod
    def _storyline(lines, pool, speakers, suspects, clue, total, people):
        """One short, connected argument. Each line answers the one before it, and each clue is only argued once."""
        def add(name, text, **names):
            lines.append((name, text.format(**names)))

        def has(name):
            return people.get(name, {}).get("has_clue", False)

        def hits(name):
            return people.get(name, {}).get("hits", 0)

        def best_fit(exclude):
            ranked = [n for n in speakers if n not in exclude]
            top = max(hits(n) for n in ranked)
            return random.choice([n for n in ranked if hits(n) == top])

        def weigh_all_clues(asker, speaker, avoid):
            """speaker names whoever fits the most clues, and that person answers."""
            best = best_fit(avoid)
            h = hits(best)
            add(speaker, random.choice(BESTFIT), p=asker, best=best, hits=h, total=total)
            add(best, random.choice(BEST_ALL if h == total else BEST_SOME), p=speaker, hits=h, total=total)
            return best

        if random.random() < 0.5:
            # Storyline 1: the newest clue, then a reminder that one clue is fake, then all the clues together.
            holders = [n for n in pool if has(n)]
            target = random.choice(holders) if holders else None
            if target:
                pool.remove(target)
            a, b, c = pool.pop(), pool.pop(), pool.pop()
            if target:
                others = [n for n in speakers if has(n) and n not in (a, target)]
                other = random.choice(others) if others else None
                add(a, random.choice(ACCUSE_CLUE), t=target, c=clue)
                add(target, random.choice(DEFEND_SHARED if other else DEFEND_COMMON), a=a, c=clue, o=other)
                add(b, random.choice(CAUTION_HOLDER), p=target, c=clue)
            else:
                add(a, random.choice(LEAD_NOBODY), c=clue)
                add(b, random.choice(CAUTION_NOBODY), p=a)
            if total >= 2:
                best = weigh_all_clues(b, c, (c, a))
                add(random.choice([n for n in speakers if n != best]), random.choice(CLOSER), p=best)
            else:
                add(c, random.choice(WAIT_ONE), p=b)
                add(random.choice([n for n in speakers if n != c]), random.choice(AGREE_WAIT), p=c)
        else:
            # Storyline 2: an alibi that holds up or falls apart.
            a = pool.pop()
            target = (suspects or {}).get(a)
            if target in pool:
                pool.remove(target)
            else:
                target = pool.pop()
            w, b = pool.pop(), pool.pop()
            add(a, random.choice(ALIBI_ASK), t=target)
            add(target, random.choice(ALIBI_ANSWER), a=a, w=w)
            if random.random() < 0.6:                       # the alibi holds
                add(w, random.choice(ALIBI_HOLDS), a=a, t=target)
                add(a, random.choice(ALIBI_ACCEPT), w=w, t=target)
                if total >= 2:
                    weigh_all_clues(a, b, (b, a))
                else:
                    add(b, random.choice(WAIT_ONE), p=a)
            else:                                           # it doesn't
                add(w, random.choice(ALIBI_SHAKY), a=a, t=target)
                add(a, random.choice(ALIBI_PUSH), w=w, t=target)
                add(target, random.choice(ALIBI_EXPLAIN), a=a)
                add(b, random.choice(ALIBI_BELIEVE), p=target)
        return lines


# Each exchange is a list of (who, line). a, b and c are different people; {a}/{b}/{c} are their names.
BANTER = [
    [("a", "{b}, did you bring snacks, or just opinions?"),
     ("b", "Both, {a}. The snacks are better."),
     ("c", "I'll take the snacks and skip the opinions, {b}.")],
    [("a", "{b}, do you know where the extra blankets went?"),
     ("b", "Last I saw, {a}, they were by the couch."),
     ("c", "Found them, {b}. They were under the pillows.")],
    [("a", "{b}, I'm picking the game tonight. Don't argue."),
     ("b", "I'll argue if it's charades, {a}."),
     ("c", "Charades is great, {b}. You're just scared of losing.")],
    [("a", "Okay {b}, who's staying up the latest?"),
     ("b", "Me, {a}, obviously. I never sleep at these."),
     ("c", "Bold, {b}. You fell asleep before the movie last time.")],
    [("a", "{b}, is it just me, or is the weather getting worse?"),
     ("b", "It's definitely louder, {a}. Stay near the lights."),
     ("c", "I'll grab flashlights, {b}. Somebody has to be ready.")],
    [("a", "{b}, pass me something salty. I'm starving."),
     ("b", "Here, {a}. Share it, please.")],
    [("a", "Be honest, {b}. Best gathering ever?"),
     ("b", "Top three at least, {a}.")],
    [("a", "{b}, can we call a truce on the teasing tonight?"),
     ("b", "Truce, {a}. But only until dessert.")],
]

AGREE = [
    "Honestly, {p}, I was thinking the same thing.",
    "Same here, {p}. Let's make it a good night.",
    "{p} is right. No arguments from me.",
]

# What people say right after something happens. {v} is the person who just left the game.
REACTIONS = {
    "murdered": [
        [("a", "I can't believe {v} is gone. We were laughing a minute ago."),
         ("b", "I know, {a}. Nobody go anywhere alone from now on.")],
        [("a", "{v}?! This isn't funny anymore. Who would do that?"),
         ("b", "I wish I knew, {a}. Let's go over the clue together.")],
        [("a", "Poor {v}. They were right here a second ago."),
         ("b", "Stay calm, {a}. The only way through is to figure out who did it.")],
    ],
    "voted_out": [
        [("a", "We sent {v} home and they were innocent. That one's on us."),
         ("b", "Don't say that, {a}. We only had the clues we had.")],
        [("a", "Wow, {v} was innocent. Now I don't trust anyone's guess."),
         ("b", "Fair, {a}. Let's be more careful this time.")],
    ],
    "stalemate": [
        [("a", "Nobody got a majority. So we're all just standing here suspicious?"),
         ("b", "Pretty much, {a}. Somebody had better pick a theory.")],
    ],
}

# {t} is the person being accused.
ACCUSE_FIRST = [
    "{t}, the clues fit you a little too well. Care to explain?",
    "I'm just saying, {t}, you were close to the lights when they went out.",
    "Okay {t}, be honest. Where were you when it happened?",
    "{t}, you've been awfully quiet. That's suspicious.",
    "Let's start with {t}. Their stuff matches the clue.",
]
ACCUSE_NEXT = [
    "Okay, new question. {t}, what exactly were you doing?",
    "Hold on, what about {t}? Nobody has checked their stuff yet.",
    "Different theory: {t} had the time and the chance.",
    "{t} still hasn't explained anything. Doesn't that bother anyone?",
    "Wait, {t} is being weirdly calm about all this. Anyone else notice?",
]

# Used when the newest clue is known. {c} is what the clue says, e.g. "blue hoodie".
ACCUSE_CLUE = [
    'The newest clue says "{c}", and {t} has that.',
    '"{c}" is on the clue. {t}, isn\'t that yours?',
    'Look at the clue: "{c}". {t} has it.',
    "{t}, that clue says \"{c}\". That's your stuff.",
]
DEFEND_COMMON = [
    '"{c}" is pretty common, {a}. That\'s not proof.',
    'So I have "{c}", {a}. That doesn\'t make me the murderer.',
]
DEFEND_SHARED = [
    'So does {o}, {a}. "{c}" doesn\'t prove anything.',
    '{o} has "{c}" too, {a}. Why only me?',
]
SIDE_CLUE = [
    "{p} still has that item, though. That's hard to ignore.",
    "I'd feel better if {p} didn't have that, honestly.",
]

# Storyline pieces. {p} is whoever spoke just before.
LEAD_NOBODY = [
    'Nobody here has "{c}". Either that clue is fake or someone is hiding something.',
]
CAUTION_HOLDER = [
    "{p} has a point. One clue is planted, so let's not lock onto this one yet.",
    "Careful, {p}. One of these clues is fake, and it could be that one.",
]
CAUTION_NOBODY = [
    "Remember, {p}, one clue is planted. Maybe that's the fake one.",
    "{p}, there's a planted clue in there somewhere. That might be it.",
]
WAIT_ONE = [
    "One clue isn't much, {p}. Let's wait for the next one before blaming anyone.",
    "It's early, {p}. One clue could point anywhere.",
]
AGREE_WAIT = [
    "Agreed, {p}. Nobody gets blamed yet. Stay together.",
    "Fair, {p}. Let's stay in pairs and watch for the next clue.",
]
BESTFIT = [
    "Then let's use every clue, {p}. {best} fits {hits} of the {total}.",
    "Okay, {p}, all the clues together: {best} fits {hits} of {total}.",
]
BEST_ALL = [
    "I fit every clue, {p}. That still doesn't make me the murderer.",
]
BEST_SOME = [
    "Fitting {hits} of {total} isn't proof, {p}. Lots of us do.",
    "{hits} of {total}, {p}? That's thin. Keep looking.",
]
CLOSER = [
    "{p} could be right, but we only get one shot. Let's vote carefully.",
    "Let's think about what {p} said before we vote.",
]
ALIBI_ASK = [
    "{t}, where were you when the lights went out?",
    "Okay {t}, what exactly were you doing just now?",
    "{t}, be honest. Who were you with?",
]
ALIBI_ANSWER = [
    "With {w}, {a}. We were by the window the whole time.",
    "I was with {w}, {a}. Ask them.",
    "{w} was right next to me the entire time, {a}.",
]
ALIBI_HOLDS = [
    "It's true, {a}. {t} never left my side.",
    "That's right, {a}. {t} was with me the whole time.",
]
ALIBI_ACCEPT = [
    "Okay, {w}, I believe you. So it isn't {t}. Who is it, then?",
    "Fine, {w}. That clears {t}. So who does it leave?",
]
ALIBI_SHAKY = [
    "Mostly, {a}. {t} did disappear for a minute.",
    "Sort of, {a}. {t} stepped away for a bit.",
]
ALIBI_PUSH = [
    "A minute is plenty, {w}. {t}, explain that.",
    "Stepped away, {w}? {t}, where did you go?",
]
ALIBI_EXPLAIN = [
    "I went to grab a flashlight, {a}. I came right back, I swear.",
    "I needed the bathroom, {a}. That's all. Honest.",
]
ALIBI_BELIEVE = [
    "That's believable, {p}. But I'm keeping an eye on you.",
    "{p}, that sounds true to me. Let's see what the clues say.",
]

# {a} is the person who just accused them.
DEFEND = [
    "Me, {a}? That's a stretch. Look at the clues again.",
    "Whoa, {a}, I was nowhere near it. Ask anyone.",
    "That's not fair, {a}. You're just guessing.",
    "{a}, if I did it, why would I stand here arguing about it?",
    "Funny, {a}. You're the one pointing fingers the fastest.",
]

# {p} is the person who just answered the accusation.
SIDE = [
    "{p} sounds honest, but the clues still bother me.",
    "Hold on, {p}, you didn't really answer that.",
    "I'm with {p} for now. We need more proof.",
    "{p}, if you're innocent, show us your stuff.",
    "Let's not pile on {p} until the clues line up.",
]
