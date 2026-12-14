"""The game rules. Nothing in here talks to Discord directly."""
import asyncio
import itertools
import random
import re
from collections import Counter

from .cast import FEATURES, FEATURES_PER_GAME, NAMES, pronouns

# ---- Settings you can change ----------------------------------------------
VOTE_SECONDS = 30      # how long players have to vote each round
DISCUSS_SECONDS = 30   # members can chat for this long before each vote (they can skip it)
LINE_DELAY = 4.0       # each dialogue line waits up to half of this (higher = slower)
SECTION_DELAY = 2.0    # pause between sections of a round
FINAL_ALIVE = 3        # murderer wins when only this many characters are left (murderer included)
DETECTIVE_ACCURACY = 0.75   # chance a clue is true while the detective is alive
LUCK_ACCURACY = 0.5    # chance a clue is true after the detective is gone
REVEAL_EVERY = 2       # after the detective is gone, clues are checked in batches of this size
INTRO_DELAY = 2.5      # seconds to read each intro message; longer messages wait a little extra
JOIN_WAIT = 12         # seconds to press "I'm playing" before the suspects appear
MAX_WAIT = 15          # longest players wait on the AI before the backup lines are used
RULE_PACE = 1.6        # seconds between lines as the rules appear
ROW_PACE = 1.0         # seconds between lines as the item key and suspects appear
NIGHT_PACE = 2.5       # seconds between beats when the lights go out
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

    def __init__(self, io, story, rng=None, pause=asyncio.sleep, styles=None, avoid=(), taken=()):
        self.io, self.story, self.pause = io, story, pause
        self.styles = styles or {}
        self.taken = taken                   # titles of earlier games
        self.rng = rng or random.Random()
        self.alive = list(NAMES)
        self.dead = {}                       # name -> how they left
        self.murderer, self.detective, self.medic = self.rng.sample(NAMES, 3)
        # Different item categories from the game before.
        keys = self.rng.sample([k for k in FEATURES if k not in avoid], FEATURES_PER_GAME)
        self.features = keys
        combos = list(itertools.product((0, 1), repeat=len(keys)))
        self.profile = {
            name: dict(zip(keys, combo))
            for name, combo in zip(NAMES, self.rng.sample(combos, len(NAMES)))
        }
        self.to_clue = []                    # item categories still to get a clue this time round
        self.newest = None                   # the clue given last
        self.clues = []                      # {"key", "choice", "text", "true", "judged", "detective"}
        self.accusations = []                # (accuser, accused) from every conversation shown
        self.players = {}                    # user_id -> {"correct", "votes", "first"}
        self.participants = set()            # members who joined or talked: a vote waits for them

    # ---- helpers ----
    def belongings(self, name, words=False):
        out = []
        for key, choice in self.profile[name].items():
            icon, label = FEATURES[key]["options"][choice]
            out.append(label if words else icon)
        return ", ".join(out) if words else " ".join(out)

    def hits(self, name):
        """How many clues point at this character (clues already proved false point the other way)."""
        score = 0
        for clue in self.clues:
            match = self.profile[name][clue["key"]] == clue["choice"]
            score += match != (clue["judged"] and not clue["true"])
        return score

    def next_clue(self):
        """A new clue about one of the murderer's items. It is not always true."""
        if not self.to_clue:
            self.to_clue = self.rng.sample(self.features, len(self.features))
        key = self.to_clue.pop(0)
        by_detective = self.detective in self.alive
        true = self.rng.random() < (DETECTIVE_ACCURACY if by_detective else LUCK_ACCURACY)
        real = self.profile[self.murderer][key]
        choice = real if true else 1 - real
        icon, label = FEATURES[key]["options"][choice]
        wordings = [f"{icon} " + fix_articles(w.format(label)) for w in FEATURES[key]["clues"]]
        unused = [w for w in wordings if w not in {c["text"] for c in self.clues}]
        clue = {"key": key, "choice": choice, "label": label, "text": self.rng.choice(unused or wordings),
                "true": true, "judged": False, "detective": by_detective}
        self.clues.append(clue)
        self.newest = clue
        return clue["text"]

    @staticmethod
    def verdict(clue):
        return f"✅ {clue['text']}" if clue["true"] else f"❌ ~~{clue['text']}~~"

    def clue_list(self):
        rows = [self.verdict(c) if c["judged"] else f"• {c['text']}" for c in self.clues]
        about = ("-# From the detective: right about 3 times in 4" if self.detective in self.alive else
                 "-# Unchecked clues without the detective are 50/50")
        return "### 🔎 Clues so far\n" + about + "\n" + "\n".join(rows or ["• None yet"])

    def check_clues(self):
        """Once the detective is gone, say which of the newer clues were true, a batch at a time."""
        waiting = [c for c in self.clues if not c["detective"] and not c["judged"]]
        if len(waiting) < REVEAL_EVERY:
            return None
        for clue in waiting:
            clue["judged"] = True
        return "### 🕵️ Clue check\n" + "\n".join(self.verdict(c) for c in waiting)

    def detective_report(self):
        """One-time reveal when the detective dies: their clues checked, and a shortlist of suspects."""
        mine = [c for c in self.clues if c["detective"]]
        for clue in mine:
            clue["judged"] = True
        right = sum(c["true"] for c in mine)
        innocents = [n for n in self.alive if n != self.murderer]
        # One innocent is crossed off per true clue, but at least one always stays beside the murderer.
        removed = set(self.rng.sample(innocents, max(0, min(right, len(innocents) - 1))))
        shortlist = [n for n in NAMES if n in self.alive and n not in removed]
        checked = "\n".join(self.verdict(c) for c in mine) or f"{pronouns(self.detective)['he'].title()} had not found any clues yet."
        return (f"### 🕵️ The detective's case file\n{checked}\n\n"
                f"**Suspect shortlist** ({right} true clue{'' if right == 1 else 's'}, "
                f"the murderer is one of these):\n" + "\n".join(self.io.tag(n) for n in shortlist))

    def remove(self, name, how):
        """Take a character out. Returns the role to announce, if they had one."""
        role = {self.detective: "detective", self.medic: "medic"}.get(name)
        self.alive.remove(name)
        self.dead[name] = f"{how}, the {role}" if role else how
        return role

    def expected(self):
        """Everyone a vote or discussion must wait for before it can end early."""
        return set(self.players) | self.participants | set(getattr(self.io, "joined", ()))

    def facts(self):
        """What the cousins could actually point at: the newest clue and who matches it."""
        if not self.newest:
            return None
        key, choice = self.newest["key"], self.newest["choice"]
        people = {name: {"hits": self.hits(name), "has_clue": self.profile[name][key] == choice}
                  for name in self.alive}
        return {"clue": self.newest["label"], "total": len(self.clues), "people": people}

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
        marks = {(True, True): " (confirmed true)", (True, False): " (proved false)"}
        clues = " ".join(c["text"] + marks.get((c["judged"], c["true"]), "") for c in self.clues) or "none yet"
        return (f"Setting: {setting}\nStill here (the only people who may speak):\n{people}\n"
                f"Gone (never speak, but may be mentioned): {out}\n"
                f"Clues so far (some may be wrong): {plain(clues)}\n{extra}"
                + ("\nHow each one talks (copy the style, stay all-ages):\n"
                   + "\n".join(f"- {n}: {s}" for n, s in self.styles.items() if n in self.alive)
                   if self.styles else ""))

    def aftermath(self, who, what, clue=None, survived=False):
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
            (f"{who} survived and speaks, shaken. " if survived else f"{who} is gone and must not speak. ")
            + "Nobody knows who the murderer is, "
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
                others = [n for n in self.alive if n != speaker]
                best = max(self.hits(n) for n in others)
                suspects[speaker] = self.rng.choice([n for n in others if self.hits(n) == best])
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

    async def unfold(self, header, rows, pace):
        """Post a section a line at a time, so it doesn't all land at once."""
        reveal = getattr(self.io, "reveal_rows", None)
        if reveal:
            await reveal(header, rows, self.pause, pace)
        else:
            await self.io.say("\n".join([header, *rows]))

    async def show_talk(self, accusing, lines):
        """Post a finished conversation under its heading."""
        await self.io.say("### 🗯️ Who did it?" if accusing else "### 💬 Cousin chatter")
        self.accusations += [(line[0], line[2]) for line in lines if len(line) > 2]
        await self.io.dialogue([line[:2] for line in lines])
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
        self.title = self.story.title(self.taken)
        header = f"{DIVIDER}\n# 🔪 Murder Mystery\n## {self.title}"
        reveal = getattr(self.io, "reveal", None)
        if reveal:                                   # shown a sentence at a time, so it reads at a natural pace
            await reveal(header, setting, self.pause)
        else:
            await self.io.say(f"{header}\n{setting}")
        await self.pause(INTRO_DELAY - 1)
        await self.unfold(
            f"{DIVIDER}\n### 📖 How to play",
            [
                "🔪 One cousin is secretly the murderer",
                "🕵️ One is secretly the **detective**, whose clues are right about 3 times in 4",
                "🩺 One is secretly the **medic**, who protects one cousin each night (it can be the medic)",
                "🔎 Match the clues to people's items",
                "⚠️ **If the detective dies, new clues are only 50/50**",
                "🗳️ More than half the votes sends someone out",
                "⭐ Every correct vote earns you a point",
                f"🩸 The murderer wins if only {FINAL_ALIVE} cousins are left, murderer included",
            ],
            RULE_PACE,
        )
        join = getattr(self.io, "open_join", None)
        if join:                                     # a button so the vote knows who is playing
            await join()
        await self.pause(JOIN_WAIT if join else INTRO_DELAY)
        # The key appears first, then the cousins one at a time.
        await self.unfold(f"{DIVIDER}\n### 🧾 The suspects", self.roster().split("\n"), ROW_PACE)
        await self.pause(INTRO_DELAY + 2)
        for number in itertools.count(1):
            await self.pause(SECTION_DELAY)
            await self.io.say(f"{DIVIDER}\n## 🕯️ Round {number}\n{DIVIDER}")
            lines, accusing = await self.ready_talk(), number > 1

            # The medic picks first, without knowing who the murderer will go for.
            shield = self.rng.choice(self.alive) if self.medic in self.alive else None
            victim = self.rng.choice([n for n in self.alive if n != self.murderer])
            saved = victim == shield

            night = "### 🌑 The lights go out...\n"
            if saved:
                story = await self.story.rescue(victim)
                outcome = f"🛡️ {self.io.tag(victim)} was attacked, but **the medic saved {pronouns(victim)['him']}!** Nobody dies."
                role = None
            else:
                story = await self.story.murder(victim, setting)
                role = self.remove(victim, f"murdered, round {number}")
                outcome = f"💀 {self.io.tag(victim)} is dead."
                if role:
                    outcome += f"\n🎭 {pronouns(victim)['he'].title()} was the **{role}**!"
            night += f"*{' '.join(story.split())}*\n\n"
            if shield:
                night += f"🩺 The medic protected {self.io.tag(shield)} tonight.\n{DIVIDER}\n"
            night += outcome

            report = check = clue = None
            if role == "detective":
                report = self.detective_report()
            else:
                clue = self.next_clue()
                night += f"\n\n🔎 **New clue:** {clue}"
                check = self.check_clues()
            # The talk about tonight is written while players read the first conversation.
            # It stands on its own, so it doesn't continue the pre-murder banter.
            event = ("saved" if saved else "murdered", victim)
            happened = (f"{victim} was just attacked, but the medic saved {pronouns(victim)['him']}." if saved
                        else f"{victim} was just murdered.")
            if len(self.alive) > FINAL_ALIVE:
                self.pending = asyncio.create_task(self.write_talk(
                    setting, True, self.aftermath(victim, happened, clue, survived=saved), event=event))
            await self.show_talk(accusing, lines)
            header, *rows = night.split("\n")
            await self.unfold(header, rows, NIGHT_PACE)     # one beat at a time, for suspense
            for extra_message in (report, check):
                if extra_message:
                    await self.pause(SECTION_DELAY)
                    await self.io.say(extra_message)
            if len(self.alive) <= FINAL_ALIVE:
                break

            await self.pause(LINE_DELAY)
            await self.show_talk(True, await self.ready_talk())
            await self.io.say("### 🧾 Who's left\n" + self.roster())
            await self.io.say(self.clue_list())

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
                    f"Great detective work, {winners}\n\n{self.cast_reveal()}"
                )
                await self.case_review()
                return True
            if chosen:
                role = self.remove(chosen, f"wrongly voted out, round {number}")
                extra = self.aftermath(
                    chosen, f"{chosen} was just voted out, and turned out to be innocent."
                )
                event = ("voted_out", chosen)
                unmasked = f"\n🎭 {pronouns(chosen)['he'].title()} was the **{role}**!" if role else ""
                await self.io.say(f"### 🗳️ Votes\n{tally}\n\n{self.io.tag(chosen)} is thrown out... **and was innocent.** 😬{unmasked}")
                if len(self.alive) <= FINAL_ALIVE:
                    break
                if role == "detective":
                    await self.io.say(self.detective_report())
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
            f"{self.io.tag(self.murderer)} all along!\n\n{self.cast_reveal()}"
        )
        await self.case_review()
        return False

    def cast_reveal(self):
        return (f"🔪 Murderer: {self.io.tag(self.murderer)}\n"
                f"🕵️ Detective: {self.io.tag(self.detective)}\n"
                f"🩺 Medic: {self.io.tag(self.medic)}")

    def evidence(self):
        """Every clue from the game that really did point at the murderer."""
        true = [c["text"] for c in self.clues if c["true"]]
        wrong = len(self.clues) - len(true)
        text = f"### 🔍 The evidence against {self.io.tag(self.murderer)}\n"
        text += "\n".join(f"✅ {t}" for t in true) or "None of the clues this game were true."
        if wrong:
            text += f"\n-# {wrong} other clue{'s were' if wrong > 1 else ' was'} false."
        return text

    def accuser_ranking(self):
        """How often each character's finger-pointing landed on the murderer."""
        tally = {}
        for accuser, accused in self.accusations:
            if accuser != self.murderer:         # the murderer is only ever deflecting
                right, total = tally.get(accuser, (0, 0))
                tally[accuser] = (right + (accused == self.murderer), total + 1)
        text = "### 🏆 Accuser rankings\n"
        if not tally:
            return text + "Nobody innocent pointed a finger this game."
        ranked = sorted(tally, key=lambda n: (-tally[n][0] / tally[n][1], -tally[n][0], tally[n][1]))
        score = lambda n: tally[n][0] / tally[n][1]
        best, worst = score(ranked[0]), score(ranked[-1])
        for name in ranked:
            right, total = tally[name]
            mark = "🥇" if best and score(name) == best else "🙈" if score(name) == worst else "•"
            text += f"{mark} {self.io.tag(name)}: {right} of {total} on target\n"
        quiet = [n for n in NAMES if n not in tally and n != self.murderer]
        if quiet:
            text += f"-# Never accused anyone: {', '.join(quiet)}\n"
        return text + "-# 🥇 best accuser · 🙈 least accurate"

    async def case_review(self):
        """Shown with the reveal, then cleared away with the rest of the story."""
        await self.io.say(self.evidence())
        await self.io.say(self.accuser_ranking())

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
