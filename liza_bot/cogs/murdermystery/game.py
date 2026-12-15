"""The game rules. Nothing in here talks to Discord directly."""
import asyncio
import contextlib
import itertools
import logging
import random
import re
from collections import Counter

from .cast import FEATURES, FEATURES_PER_GAME, NAMES, pronouns
from .tells import TELLS, choose_victim, plan_accusations, plan_question

log = logging.getLogger("murdermystery")

# ---- Settings you can change ----------------------------------------------
VOTE_SECONDS = 30      # how long players have to vote each round
DISCUSS_SECONDS = 30   # members can chat for this long before each vote (they can skip it)
LINE_DELAY = 3.4       # each dialogue line waits up to half of this (higher = slower)
SECTION_DELAY = 2.0    # pause between sections of a round
FINAL_ALIVE = 3        # murderer wins when only this many characters are left (murderer included)
DETECTIVE_ACCURACY = 1.0    # chance a clue is true while the detective is alive
LUCK_ACCURACY = 0.5    # chance a clue is true after the detective is gone
REVEAL_EVERY = 2       # after the detective is gone, clues are checked in batches of this size
DETECTIVE_EVERY = 2    # while the detective is alive, they give a clue every this many rounds
INTRO_DELAY = 2.5      # seconds to read each intro message; longer messages wait a little extra
JOIN_WAIT = 12         # seconds to press "I'm playing" before the suspects appear
MAX_WAIT = 40          # longest players wait on the AI before the backup lines are used
RULE_PACE = 1.6        # seconds between lines as the rules appear
ROW_PACE = 0.9         # seconds between lines as lists appear (cousins arrive two at a time)
VERDICT_PACE = 2.2     # seconds between lines of the final verdict
NIGHT_PACE = 2.5       # seconds between beats when the lights go out
SPACER = "\u200b"                    # an empty-looking line, for a little extra room
DIVIDER = "━━━━━━━━━━━━━━━━━━━━━━"   # line drawn above every section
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
        self.case_file = None                # (checked clues, shortlist), once the detective is gone
        self.round_accusations = []          # (accuser, accused) in the order said, this round only
        self.caught = False                  # did the players vote out the murderer?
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
        if self.murderer == "Vivian" and not by_detective:
            true = False                     # her tell: see tells.py
        real = self.profile[self.murderer][key]
        choice = real if true else 1 - real
        icon, label = FEATURES[key]["options"][choice]
        wordings = [f"{icon} " + fix_articles(w.format(label)) for w in FEATURES[key]["clues"]]
        unused = [w for w in wordings if w not in {c["text"] for c in self.clues}]
        clue = {"key": key, "choice": choice, "label": label, "text": self.rng.choice(unused or wordings),
                "true": true, "judged": by_detective, "detective": by_detective}   # the detective is never wrong
        self.clues.append(clue)
        self.newest = clue
        return clue["text"]

    @staticmethod
    def verdict(clue):
        return f"✅ {clue['text']}" if clue["true"] else f"❌ ~~{clue['text']}~~"

    def clue_list(self):
        rows = [self.verdict(c) if c["judged"] else f"• {c['text']}" for c in self.clues]
        about = ("-# From the detective: always right, one every other round" if self.detective in self.alive else
                 "-# Unchecked clues without the detective are 50/50")
        return "### 🔎 Clues so far\n" + about + "\n" + "\n".join(rows or ["• None yet"])

    def check_clues(self):
        """Every two clues, say which of the unchecked ones were true."""
        waiting = [c for c in self.clues if not c["judged"]]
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
        self.case_file = (checked, shortlist)
        return self.case_text()

    def case_text(self):
        """The detective's findings. Anyone on the shortlist who has since left is crossed out."""
        if not self.case_file:
            return None
        checked, shortlist = self.case_file
        right = checked.count("✅")
        names = "\n".join(self.io.tag(n) if n in self.alive else f"~~{self.io.tag(n)}~~ (out)" for n in shortlist)
        return (f"### 🕵️ The detective's case file\n{checked}\n\n"
                f"**Suspect shortlist** ({right} true clue{'' if right == 1 else 's'}, "
                f"the murderer is one of these):\n{names}")

    def likeliest_text(self):
        """Everyone still in, from most to least likely going by the clues. Tells are not considered."""
        known = [c for c in self.clues if c["judged"]]     # certain to be right or wrong
        shortlist = self.case_file[1] if self.case_file else None
        ranked = []
        for name in (n for n in NAMES if n in self.alive):
            if any((self.profile[name][c["key"]] == c["choice"]) != c["true"] for c in known):
                why = "ruled out by a confirmed clue"
            elif shortlist is not None and name not in shortlist:
                why = "not on the detective's shortlist"
            else:
                why = None
            ranked.append((why, self.hits(name), name))
        ranked.sort(key=lambda r: (r[0] is not None, -r[1]))
        rows, place, last = [], 0, None
        for index, (why, fits, name) in enumerate(ranked, 1):
            if why:
                rows.append(f"❌ {self.io.tag(name)}: {why}")
                continue
            if fits != last:
                place, last = index, fits
            detail = f"fits {fits} of {len(self.clues)} clues" if self.clues else "no clues yet"
            rows.append(f"**{place}.** {self.io.tag(name)}: {detail}")
        return ("### 📊 Likeliest suspects\n-# Most to least likely, going by the clues and shortlist only. "
                "Tells aren't counted.\n" + "\n".join(rows))

    def round_accusation_text(self):
        """Who accused who this round, in the order it happened."""
        rows = [f"{i}. {self.io.tag(a)} → {self.io.tag(t)}" for i, (a, t) in enumerate(self.round_accusations, 1)]
        return "\n".join(["### 👉 Who accused who this round", *(rows or ["• Nobody accused anyone this round"]),
                          "-# Press **Accusation history** for every round so far"])

    def accusation_list(self):
        """Everyone who has pointed a finger so far, and at whom."""
        table = {}
        for accuser, accused in self.accusations:
            table.setdefault(accuser, Counter())[accused] += 1
        rows = []
        for accuser in (n for n in NAMES if n in table):
            targets = ", ".join(
                (name if name in self.alive else f"~~{name}~~") + (f" ×{times}" if times > 1 else "")
                for name, times in table[accuser].items())
            gone = "" if accuser in self.alive else " 💀"
            rows.append(f"{self.io.tag(accuser)}{gone} → {targets}")
        note = ["-# 💀 or crossed out means they're gone"] if self.dead and rows else []
        return "\n".join(["### 👉 Who has accused who", *(rows or ["• Nobody has accused anyone yet"]), *note])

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

    def context(self, setting, accusing, extra=""):
        """What the AI is told. Belongings and clues are left out until there's been a murder."""
        if accusing:
            people = "\n".join(f"- {n} has: {self.belongings(n, words=True)}" for n in self.alive)
        else:
            people = ", ".join(self.alive)
        out = ", ".join(f"{n} ({how})" for n, how in self.dead.items()) or "nobody"
        text = (f"Setting: {setting}\nStill here (the only people who may speak):\n{people}\n"
                f"Gone (never speak, but may be mentioned): {out}\n")
        if accusing:
            marks = {(True, True): " (confirmed true)", (True, False): " (proved false)"}
            clues = " ".join(c["text"] + marks.get((c["judged"], c["true"]), "") for c in self.clues)
            text += f"Clues so far (some may be wrong): {plain(clues) or 'none yet'}\n{extra}"
        notes = [f"- {n}: {s}" for n, s in self.styles.items() if n in self.alive]
        if notes:
            text += ("\nPersonality hints (for attitude and humor only; every line is still proper English):\n"
                     + "\n".join(notes))
        return text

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

    def start_talk(self, setting, accusing, extra="", event=None):
        """Start writing a conversation. Returns (task, backup); both give (lines, accusations planned).

        The game decides who accuses whom, so the murderer's tell really shows up.
        Each conversation stands on its own, so it never replies to a line from an earlier one.
        """
        plan = plan_accusations(self) if accusing else None
        question = plan_question(self, plan) if accusing else None
        speakers, facts = list(self.alive), self.facts() if accusing else None
        quiet = "Ella" if self.murderer == "Ella" else None             # her tell
        guarded = self.murderer if self.murderer in ("Shaun", "Jill") else None
        context = self.context(setting, accusing, extra)

        async def write():
            lines = await self.story.discussion(
                speakers, context, plan, event, facts,
                required=[pair for pair in plan or [] if pair[0] == self.murderer],
                quiet=quiet, guarded=guarded, question=question,
            )
            return lines, plan

        def backup():
            return self.story.backup(speakers, plan, event, facts, quiet=quiet, question=question), plan

        return asyncio.create_task(write()), backup

    async def ready_talk(self):
        """The conversation being written, or the backup if the AI is taking too long."""
        done, _ = await asyncio.wait({self.pending}, timeout=1)
        if not done:
            typing = getattr(self.io, "typing", None)       # show that something is coming
            async with typing() if typing else contextlib.nullcontext():
                done, _ = await asyncio.wait({self.pending}, timeout=MAX_WAIT)
        if done:
            lines, plan = self.pending.result()
        else:
            log.warning("The AI took more than %d seconds; using the backup dialogue", MAX_WAIT)
            self.pending.cancel()
            lines, plan = self.backup()
        said = [(a, t) for a, t in plan or [] if any(name == a and t in text for name, text in lines)]
        self.accusations += said
        self.round_accusations += said
        return lines

    async def unfold(self, header, rows, pace, view=None):
        """Post a section a line at a time, so it doesn't all land at once."""
        reveal = getattr(self.io, "reveal_rows", None)
        if reveal:
            await reveal(header, rows, self.pause, pace, **({"view": view} if view else {}))
        else:
            await self.io.say("\n".join([header, *rows]))

    async def show_talk(self, accusing, lines):
        """Post a finished conversation under its heading."""
        await self.io.say(f"{DIVIDER}\n" + ("### 🗯️ Who did it?" if accusing else "### 💬 Cousin chatter"))
        await self.io.dialogue(lines)
        await self.pause(SECTION_DELAY)

    async def section(self, header, rows, pace=ROW_PACE):
        """A divided section that fills in gradually."""
        await self.unfold(f"{DIVIDER}\n{header}", rows, pace)

    async def post(self, text, pace=ROW_PACE):
        """Like section, for text whose first line is its heading."""
        header, *rows = text.split("\n")
        await self.section(header, rows, pace)

    def roster_rows(self):
        """The roster in chunks: the key, then cousins two at a time, then who is out."""
        head, _, gone = self.roster().partition("\n\n")
        lines = head.split("\n")
        key, people = lines[:2], lines[2:]
        rows = key + ["\n".join(people[i:i + 2]) for i in range(0, len(people), 2)]
        return rows + (["\n" + gone] if gone else [])

    async def verdict_card(self, header, rows):
        """The ending: a moment of suspense, then the verdict a line at a time. It stays in the channel."""
        await self.io.say(f"{DIVIDER}\n### 🥁 The truth comes out...")
        await self.pause(SECTION_DELAY * 2)
        header = f"{DIVIDER}\n{header}"
        reveal = getattr(self.io, "final_rows", None)
        if reveal:
            await reveal(header, rows, self.pause, VERDICT_PACE)
        else:
            await self.io.final("\n".join([header, *rows]))
        await self.pause(SECTION_DELAY)

    # ---- main loop ----
    async def run(self):
        """Play to the end. Returns True if players caught the murderer."""
        setting = await self.story.intro()
        # The first conversation is written while the intro is being read, so there's less waiting.
        self.pending, self.backup = self.start_talk(setting, False)
        self.spare = None                    # next round's talk, written early in case nobody is voted out
        try:
            return await self._play(setting)
        finally:
            self.pending.cancel()
            if self.spare:
                self.spare[0].cancel()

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
                "**Roles:**",
                "🔪 One cousin is secretly the murderer",
                "🕵️ One is secretly the **detective**, whose clues are always right, but come every other round",
                "🩺 One is secretly the **medic**, who protects one cousin each night",
                "",
                "**Playthrough:**",
                "🔎 Match the clues to people's items",
                "⚠️ **Once the detective is gone, a clue comes every round, but it's only 50/50**",
                "🕵️ Those clues are only confirmed true or false every two rounds",
                "🗳️ More than half the votes sends someone out",
                "⭐ Every correct vote earns you a point. You can also vote to skip",
                "",
                "**Murderer's goal:**",
                "🎭 The murderer has a secret habit. Press **Review tells** before you vote",
                f"🩸 The murderer wins if only {FINAL_ALIVE} cousins are left, murderer included",
            ],
            RULE_PACE,
        )
        join = getattr(self.io, "open_join", None)
        if join:                                     # a button so the vote knows who is playing
            await join()
        await self.pause(JOIN_WAIT if join else INTRO_DELAY)
        # The key appears first, then the cousins one at a time.
        await self.section("### 🧾 The suspects", self.roster_rows())
        await self.pause(INTRO_DELAY + 2)
        for number in itertools.count(1):
            await self.pause(SECTION_DELAY)
            self.round_accusations = []
            await self.io.say(f"{DIVIDER}\n## 🕯️ Round {number}")
            lines, accusing = await self.ready_talk(), number > 1

            # The medic picks first, without knowing who the murderer will go for.
            shield = self.rng.choice(self.alive) if self.medic in self.alive else None
            victim = choose_victim(self, shield)
            saved = victim == shield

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
            # The medic's choice comes first, so the story that follows doesn't give it away.
            night = [f"🩺 The medic protected {self.io.tag(shield)} tonight.", DIVIDER] if shield else []
            night += [f"*{' '.join(story.split())}*", "", SPACER, *outcome.split("\n")]

            report = check = clue = None
            if role == "detective":
                report = self.detective_report()
            elif self.detective in self.alive and number % DETECTIVE_EVERY == 1:
                night += ["", "🕵️ **The detective is preparing a clue for next round...**"]
            else:
                clue = self.next_clue()
                lead = ("🕵️ **The detective found this clue:**" if self.newest["detective"]
                        else "🔎 **A clue has been found:**")
                night += ["", f"{lead} {clue}"]
                check = self.check_clues()
            # The talk about tonight is written while players read the first conversation.
            # It stands on its own, so it doesn't continue the pre-murder banter.
            event = ("saved" if saved else "murdered", victim)
            happened = (f"{victim} was just attacked, but the medic saved {pronouns(victim)['him']}." if saved
                        else f"{victim} was just murdered.")
            if len(self.alive) > FINAL_ALIVE:
                self.pending, self.backup = self.start_talk(
                    setting, True, self.aftermath(victim, happened, clue, survived=saved), event=event)
            await self.show_talk(accusing, lines)
            await self.section("### 🌑 The lights go out...", night, NIGHT_PACE)   # one beat at a time
            for extra_message in (report, check):
                if extra_message:
                    await self.pause(SECTION_DELAY)
                    await self.post(extra_message)
            if len(self.alive) <= FINAL_ALIVE:
                break

            await self.pause(LINE_DELAY)
            await self.show_talk(True, await self.ready_talk())
            await self.section("### 🧾 Who's left", self.roster_rows())
            await self.pause(SECTION_DELAY)
            await self.post(self.clue_list())
            await self.pause(SECTION_DELAY)
            note_view = getattr(self.io, "note_view", None)
            button = note_view("Accusation history", "👉", self.accusation_list()) if note_view else None
            header, *rows = self.round_accusation_text().split("\n")
            await self.unfold(f"{DIVIDER}\n{header}", rows, 0.6, view=button)

            self.io.alive = list(self.alive)         # for the buttons on the next two messages
            self.io.shortlist = self.case_text()
            self.io.suspects = self.likeliest_text()
            # Most votes without a majority leave everyone in place, so write that talk while people vote.
            stalemate = ("JUST HAPPENED: the last vote had no majority, so nobody was sent out. "
                         "The first two lines should react to the stalemate. Every line must "
                         "directly answer the line before it.")
            self.spare = self.start_talk(setting, True, stalemate, event=("stalemate", None))
            discuss = getattr(self.io, "discuss", None)
            if discuss:                              # chat opens briefly so members can talk it over
                self.participants |= set(await discuss(DISCUSS_SECONDS, self.expected()))

            votes = await self.io.vote(list(self.alive), VOTE_SECONDS, self.expected())
            for user, pick in votes.items():
                if pick == "skip":
                    self.participants.add(user)     # still a player, but not a right or wrong guess
                    continue
                record = self.players.setdefault(user, {"correct": 0, "votes": 0, "first": None})
                record["votes"] += 1
                if pick == self.murderer:
                    record["correct"] += 1
                    record["first"] = record["first"] or number
            tally = [f"{'▮' * min(c, 15)} **{c}**  {'⏭️ Skip' if n == 'skip' else n}"
                     for n, c in Counter(votes.values()).most_common()] or ["No votes"]
            chosen = majority(votes)
            skipped = chosen == "skip"
            if skipped:
                chosen = None

            spare, self.spare = self.spare, None
            if chosen:
                spare[0].cancel()                # someone is leaving, so it no longer fits
            if chosen == self.murderer:
                self.caught = True
                winners = " ".join(f"<@{u}>" for u, p in votes.items() if p == chosen)
                await self.section("### 🗳️ Votes", tally)      # part of the story: deleted afterwards
                await self.verdict_card("## 🎉 Case closed!", [
                    f"{self.io.tag(chosen)} **was the murderer!**", f"🎭 Tell: {TELLS[chosen]}",
                    f"Great detective work, {winners}", "",
                    *self.cast_reveal().split("\n")])
                await self.case_review()
                return True
            if chosen:
                role = self.remove(chosen, f"wrongly voted out, round {number}")
                extra = self.aftermath(
                    chosen, f"{chosen} was just voted out, and turned out to be innocent."
                )
                event = ("voted_out", chosen)
                result = ["", f"{self.io.tag(chosen)} is thrown out...", "**...and was innocent.** 😬"]
                if role:
                    result.append(f"🎭 {pronouns(chosen)['he'].title()} was the **{role}**!")
                await self.section("### 🗳️ Votes", tally + result, NIGHT_PACE)
                if len(self.alive) <= FINAL_ALIVE:
                    break
                if role == "detective":
                    await self.post(self.detective_report())
            else:
                verdict = ("The group voted to skip. Nobody is sent out." if skipped
                           else "No majority. Everyone stays... for now.")
                await self.section("### 🗳️ Votes", tally + ["", verdict])
                self.pending, self.backup = spare                   # ready, or nearly
                continue
            # Start on the next round's conversation right away.
            self.pending, self.backup = self.start_talk(setting, True, extra=extra, event=event)

        await self.verdict_card("## 🩸 The murderer wins", [
            f"Only {len(self.alive)} remain.", f"It was {self.io.tag(self.murderer)} all along!",
            f"🎭 Tell: {TELLS[self.murderer]}", "",
            *self.cast_reveal().split("\n")])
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
        text = "### 🏆 Most accurate accusing characters\n"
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
        return text + "-# 🥇 most accurate · 🙈 least accurate"

    async def case_review(self):
        """Shown with the reveal, then cleared away with the rest of the story."""
        await self.post(self.evidence())
        await self.pause(SECTION_DELAY)
        await self.post(self.accuser_ranking())

    def results(self):
        return {u: (r["correct"], r["votes"]) for u, r in self.players.items()}

    def stats(self):
        # A murderer who got caught didn't survive; one who won did.
        left = [n for n in NAMES if n in self.alive and not (self.caught and n == self.murderer)]
        out = [n for n in NAMES if n not in left]
        head = (f"**📊 Game stats**\n🧍 **{len(left)} of {len(NAMES)}** characters survived: "
                + (", ".join(self.io.tag(n) for n in left) or "nobody"))
        if out:
            head += "\n💀 Didn't make it: " + ", ".join(self.io.tag(n) for n in out)
        if not self.players:
            return head + "\nNobody voted this game."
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
        return "\n".join([head, *rows])
