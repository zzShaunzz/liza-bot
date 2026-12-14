"""The game rules. Nothing in here talks to Discord directly."""
import asyncio
import itertools
import random
import re
from collections import Counter

from .cast import FEATURES, FEATURES_PER_GAME, NAMES

# ---- Settings you can change ----------------------------------------------
VOTE_SECONDS = 30      # how long players have to vote each round
DISCUSS_SECONDS = 30   # members can chat for this long before each vote (they can skip it)
LINE_DELAY = 4.0       # each dialogue line waits up to half of this (higher = slower)
SECTION_DELAY = 2.0    # pause between sections of a round
FINAL_ALIVE = 4        # murderer wins when only this many characters are left
INTRO_DELAY = 2.5      # seconds to read each intro message; longer messages wait a little extra
MAX_WAIT = 15          # longest players wait on the AI before the backup lines are used
DIVIDER = "━━━━━━━━━━━━━━━━━━━━━━"   # line drawn between rounds and before the verdict
# ----------------------------------------------------------------------------

# Words that start with a vowel letter but a consonant sound ("a unicorn", "a one-eyed cat").
_CONSONANT_SOUND = r"(?!uni|use|usu|uti|one|once|eu|ur[ae])"


def fix_articles(text):
    """Turn 'a umbrella' into 'an umbrella' (leaves 'a unicorn' alone)."""
    return re.sub(rf"\b([Aa]) (?=\**{_CONSONANT_SOUND}[aeiouAEIOU])", r"\1n ", text)


def plain(text):
    """Strip Discord markdown so it reads cleanly inside an AI prompt."""
    return text.replace("**", "").replace("~~", "")


def majority(votes):
    """The name picked by more than half of the voters, or None."""
    if not votes:
        return None
    name, count = Counter(votes.values()).most_common(1)[0]
    return name if count * 2 > len(votes) else None


class Game:
    """One game.

    io must provide:
      say(text), final(text) (kept after the game), dialogue([(name, line)]),
      tag(name) -> "emoji **name**",
      vote(alive, seconds, expected) -> {user_id: name}   (expected: people who must vote before it can end early)
    """

    def __init__(self, io, story, rng=None, pause=asyncio.sleep, styles=None, avoid=()):
        self.io, self.story, self.pause = io, story, pause
        self.styles = styles or {}
        self.rng = rng or random.Random()
        self.alive = list(NAMES)
        self.dead = {}                       # name -> how they left
        self.murderer = self.rng.choice(NAMES)
        # Different item categories from the game before.
        keys = self.rng.sample([k for k in FEATURES if k not in avoid], FEATURES_PER_GAME)
        self.features = keys
        combos = list(itertools.product((0, 1), repeat=len(keys)))
        self.profile = {
            name: dict(zip(keys, combo))
            for name, combo in zip(NAMES, self.rng.sample(combos, len(NAMES)))
        }
        self.clue_order = self.rng.sample(keys, len(keys))
        self.planted = self.rng.choice(keys)  # this clue lies, until forensics catches it
        self.exposed = False
        self.newest = None                   # (feature, label) of the clue revealed last
        self.clues = []                      # revealed clue sentences
        self.revealed = {}                   # feature -> option index
        self.players = {}                    # user_id -> {"correct", "votes", "first"}
        self.participants = set()            # members who joined or talked: a vote waits for them

    # ---- helpers ----
    def belongings(self, name, words=False):
        out = []
        for key, choice in self.profile[name].items():
            icon, label = FEATURES[key]["options"][choice]
            out.append(label if words else icon)
        return ", ".join(out) if words else " ".join(out)

    def matching(self, name):
        """Could this character be the murderer? One clue may be wrong until exposed."""
        misses = sum(self.profile[name][k] != v for k, v in self.revealed.items())
        return misses <= (0 if self.exposed else 1)

    def next_clue(self):
        for key in self.clue_order:
            if key not in self.revealed:
                choice = self.profile[self.murderer][key]
                if key == self.planted:
                    choice = 1 - choice
                self.revealed[key] = choice
                icon, label = FEATURES[key]["options"][choice]
                self.newest = (key, label)
                clue = f"{icon} " + fix_articles(self.rng.choice(FEATURES[key]["clues"]).format(label))
                self.clues.append(clue)
                return clue
        if not self.exposed:
            self.exposed = True
            fake = self.revealed[self.planted]
            real = self.profile[self.murderer][self.planted]
            self.revealed[self.planted] = real
            where = self.clue_order.index(self.planted)
            self.clues[where] = f"~~{self.clues[where]}~~ (planted)"
            options = FEATURES[self.planted]["options"]
            self.newest = (self.planted, options[real][1])
            clue = (f"🕵️ Forensics: the **{options[fake][1]}** clue was planted! "
                    f"The murderer really has {options[real][0]} **{options[real][1]}**.")
            self.clues.append(clue)
            return clue
        return None

    def expected(self):
        """Everyone a vote or discussion must wait for before it can end early."""
        return set(self.players) | self.participants | set(getattr(self.io, "joined", ()))

    def facts(self):
        """What the cousins could actually point at: the newest clue and who matches it."""
        if not self.newest:
            return None
        key, label = self.newest
        people = {}
        for name in self.alive:
            hits = sum(self.profile[name][k] == v for k, v in self.revealed.items())
            people[name] = {"hits": hits, "has_clue": self.profile[name][key] == self.revealed[key]}
        return {"clue": label, "total": len(self.revealed), "people": people}

    def roster(self):
        key = "\n".join(
            " or ".join(f"{icon} {label}" for icon, label in feature["options"])
            for feature in (FEATURES[k] for k in self.features)
        )
        rows = "\n".join(f"{self.belongings(n)}  {self.io.tag(n)}" for n in NAMES if n in self.alive)
        text = "-# Key, in column order:\n-# " + key.replace("\n", "  |  ") + f"\n{rows}"
        if self.dead:
            gone = "\n".join(f"💀 ~~{n}~~ ({how})" for n, how in self.dead.items())
            text += f"\n\n**Out**\n{gone}"
        return text

    def context(self, setting, extra=""):
        people = "\n".join(f"- {n} has: {self.belongings(n, words=True)}" for n in self.alive)
        out = ", ".join(f"{n} ({how})" for n, how in self.dead.items()) or "nobody"
        clues = " ".join(self.clues) or "none yet"
        return (f"Setting: {setting}\nStill here (the only people who may speak):\n{people}\n"
                f"Gone (never speak, but may be mentioned): {out}\n"
                f"Clues so far (one may be planted): {plain(clues)}\n{extra}"
                + ("\nHow each one talks (copy the style, stay all-ages):\n"
                   + "\n".join(f"- {n}: {s}" for n, s in self.styles.items() if n in self.alive)
                   if self.styles else ""))

    def aftermath(self, who, what, clue=None):
        """Instructions that make the next conversation react to something that just happened."""
        parts = [
            f"JUST HAPPENED: {what}",
            f"The first two lines MUST react to {who} by name, in character "
            "(shock, grief, denial, nervous jokes, blame).",
        ]
        if clue:
            parts.append(f"Someone brings up the new clue once: {plain(clue)}. The rest is about where "
                         "people were, how they are acting and who is covering for whom.")
        parts += [
            "Every line must directly answer or push back on the line right before it. "
            "No one changes the subject.",
            f"{who} is gone and must not speak. Nobody knows who the murderer is, "
            "so people only suspect, never state it as fact.",
        ]
        return "\n".join(parts)

    async def write_talk(self, setting, accusing, extra="", event=None):
        """Ask the story for a conversation. Nothing is posted yet.

        Each conversation stands on its own, so it never replies to a line from an earlier one.
        """
        suspects = None
        if accusing:
            suspects = {}
            for speaker in self.alive:
                pool = [n for n in self.alive if n != speaker and self.matching(n)]
                suspects[speaker] = self.rng.choice(pool or [n for n in self.alive if n != speaker])
        speakers, facts = list(self.alive), self.facts() if accusing else None
        self.backup = lambda: self.story.backup(speakers, suspects, event, facts)
        return await self.story.discussion(
            list(self.alive), self.context(setting, extra), suspects, event,
            facts,
        )

    async def ready_talk(self):
        """The conversation being written, or the backup if the AI is taking too long."""
        done, _ = await asyncio.wait({self.pending}, timeout=MAX_WAIT)
        if done:
            return self.pending.result()
        self.pending.cancel()
        return self.backup()

    async def show_talk(self, accusing, lines):
        """Post a finished conversation under its heading."""
        await self.io.say("### 🗯️ Who did it?" if accusing else "### 💬 Cousin chatter")
        await self.io.dialogue(lines)
        await self.pause(SECTION_DELAY)

    # ---- main loop ----
    async def run(self):
        """Play to the end. Returns True if players caught the murderer."""
        setting = await self.story.intro()
        # The first conversation is written while the intro is being read, so there's less waiting.
        self.pending = asyncio.create_task(self.write_talk(setting, False))
        try:
            return await self._play(setting)
        finally:
            self.pending.cancel()

    async def _play(self, setting):
        # The intro arrives in short pieces, with a pause after each so it can be read.
        header = f"{DIVIDER}\n# 🔪 Murder Mystery"
        reveal = getattr(self.io, "reveal", None)
        if reveal:                                   # shown a sentence at a time, so it reads at a natural pace
            await reveal(header, setting, self.pause)
        else:
            await self.io.say(f"{header}\n{setting}")
        await self.pause(INTRO_DELAY - 1)
        await self.io.say(
            f"{DIVIDER}\n### 📖 How to play\n"
            "🔪 One cousin is secretly the murderer\n"
            "🔎 Each murder leaves a clue. Match it to people's items\n"
            "⚠️ **One of the first four clues is planted and false**\n"
            "🗳️ More than half the votes sends someone out\n"
            "⭐ Every correct vote earns you a point\n"
            f"🩸 The murderer wins if only {FINAL_ALIVE} cousins are left"
        )
        join = getattr(self.io, "open_join", None)
        if join:                                     # a button so the vote knows who is playing
            await join()
        await self.pause(INTRO_DELAY + 2)
        await self.io.say(f"{DIVIDER}\n### 🧾 The suspects\n" + self.roster())
        await self.pause(INTRO_DELAY + 2)
        for number in itertools.count(1):
            await self.pause(SECTION_DELAY)
            await self.io.say(f"{DIVIDER}\n## 🕯️ Round {number}\n{DIVIDER}")
            lines, accusing = await self.ready_talk(), bool(self.dead)

            victim = self.rng.choice([n for n in self.alive if n != self.murderer])
            story = await self.story.murder(victim, setting)
            self.alive.remove(victim)
            self.dead[victim] = f"murdered, round {number}"
            clue = self.next_clue()
            found = f"🔎 **Clue:** {clue}" if clue else "🔎 The murderer left nothing new behind."
            # The talk about this murder is written while players read the first conversation.
            # It stands on its own, so it doesn't continue the pre-murder banter.
            if len(self.alive) > FINAL_ALIVE:
                self.pending = asyncio.create_task(self.write_talk(
                    setting, True,
                    self.aftermath(victim, f"{victim} was just murdered.", clue),
                    event=("murdered", victim),
                ))
            await self.show_talk(accusing, lines)
            await self.io.say(f"### 🌑 The lights go out...\n*{' '.join(story.split())}*\n\n"
                              f"💀 {self.io.tag(victim)} is dead.\n\n{found}")
            if len(self.alive) <= FINAL_ALIVE:
                break

            await self.pause(LINE_DELAY)
            await self.show_talk(True, await self.ready_talk())
            await self.io.say(
                "### 🧾 Who's left\n" + self.roster() + "\n### 🔎 Clues so far\n"
                + "\n".join(f"• {c}" for c in self.clues)
            )

            discuss = getattr(self.io, "discuss", None)
            if discuss:                              # chat opens briefly so members can talk it over
                self.participants |= set(await discuss(DISCUSS_SECONDS, self.expected()))

            votes = await self.io.vote(list(self.alive), VOTE_SECONDS, self.expected())
            for user, pick in votes.items():
                record = self.players.setdefault(user, {"correct": 0, "votes": 0, "first": None})
                record["votes"] += 1
                if pick == self.murderer:
                    record["correct"] += 1
                    record["first"] = record["first"] or number
            tally = "\n".join(f"{'▮' * min(c, 15)} **{c}**  {n}" for n, c in Counter(votes.values()).most_common()) or "No votes"
            chosen = majority(votes)

            if chosen == self.murderer:
                winners = " ".join(f"<@{u}>" for u, p in votes.items() if p == chosen)
                await self.io.say(f"### 🗳️ Votes\n{tally}")    # part of the story: deleted afterwards
                await self.io.final(
                    f"{DIVIDER}\n## 🎉 Case closed!\n{self.io.tag(chosen)} **was the murderer!** "
                    f"Great detective work, {winners}"
                )
                return True
            if chosen:
                self.alive.remove(chosen)
                self.dead[chosen] = f"wrongly voted out, round {number}"
                extra = self.aftermath(
                    chosen, f"{chosen} was just voted out, and turned out to be innocent."
                )
                event = ("voted_out", chosen)
                await self.io.say(f"### 🗳️ Votes\n{tally}\n\n{self.io.tag(chosen)} is thrown out... **and was innocent.** 😬")
                if len(self.alive) <= FINAL_ALIVE:
                    break
            else:
                event = ("stalemate", None)
                extra = ("JUST HAPPENED: the last vote had no majority, so nobody was sent out. "
                         "The first two lines should react to the stalemate. Every line must "
                         "directly answer the line before it.")
                await self.io.say(f"### 🗳️ Votes\n{tally}\n\nNo majority. Everyone stays... for now.")
            # Start on the next round's conversation right away.
            self.pending = asyncio.create_task(
                self.write_talk(setting, True, extra=extra, event=event))

        await self.io.final(
            f"{DIVIDER}\n## 🩸 The murderer wins\nOnly {len(self.alive)} remain. It was "
            f"{self.io.tag(self.murderer)} all along!"
        )
        return False

    def results(self):
        return {u: (r["correct"], r["votes"]) for u, r in self.players.items()}

    def stats(self):
        if not self.players:
            return "**📊 Game stats**\nNobody voted this game."
        ranked = sorted(
            self.players.items(),
            key=lambda kv: (-kv[1]["correct"], kv[1]["first"] or 99, kv[1]["votes"]),
        )
        best = ranked[0][1]["correct"]
        rows = []
        for user, r in ranked[:40]:
            crown = "👑 " if best and r["correct"] == best else "• "
            first = f", first right in round {r['first']}" if r["first"] else ""
            rows.append(f"{crown}<@{user}>: {r['correct']}/{r['votes']} correct{first}")
        return "**📊 Game stats**\n" + "\n".join(rows)
