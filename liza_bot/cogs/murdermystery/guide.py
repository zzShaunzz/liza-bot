"""The text shown by /mmguide. The numbers come from the game's settings, so they stay correct."""
from .cast import NAMES
from .game import DETECTIVE_ACCURACY, DISCUSS_SECONDS, FINAL_ALIVE, LUCK_ACCURACY, VOTE_SECONDS
from .tells import TELLS


def guide_pages(channel_id):
    """[(title, text)], one per embed."""
    how = f"""Ten cousins, one secret murderer. Work out who it is before it's too late.

**Start** with `/murdermystery` in <#{channel_id}>, then press 🙋 **I'm playing**.
**Each round**
1. The cousins talk.
2. The lights go out and the murderer strikes.
3. A new clue appears and they argue about it.
4. Chat opens for {DISCUSS_SECONDS} seconds.
5. You have {VOTE_SECONDS} seconds to vote for a suspect, or **Skip**.

**Winning**
• More than half the votes sends a cousin out. If it's the murderer, players win.
• The murderer wins if only {FINAL_ALIVE} cousins are left, murderer included.
• Every correct vote earns a point. See `/mmleaderboard`."""
    clues = f"""**Clues** each name one of the murderer's belongings. Compare them with everyone's items.

🕵️ **Detective** (secret): while alive, clues are right {DETECTIVE_ACCURACY:.0%} of the time. When the detective dies, \
their clues are checked and a suspect shortlist appears. After that, clues are right {LUCK_ACCURACY:.0%} of the time.

🩺 **Medic** (secret): protects one cousin each night without knowing who the murderer is, so it can be \
anyone, including the medic or the murderer. If the murderer goes after that cousin, nobody dies.

Roles are revealed when that cousin leaves, and at the end.

Press **🎭 Review tells** before any vote to look through the murderer habits.

**Commands:** `/stopmm` ends a game early. `/mmgamelogs` replays past games."""
    tells = ("The murderer has a habit they only have while they're the murderer. The cousins don't know "
             "about these, but you can use them.\n\n"
             + "\n".join(f"**{n}:** {TELLS[n]}" for n in NAMES))
    return [("📖 How to play", how), ("🔎 Clues and roles", clues), ("🎭 Murderer tells", tells)]
