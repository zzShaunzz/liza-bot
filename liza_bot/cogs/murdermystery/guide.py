"""The text shown by /mmguide. The numbers come from the game's settings, so they stay correct."""
import discord

from .cast import NAMES
from .game import DISCUSS_SECONDS, FINAL_ALIVE, LUCK_ACCURACY, VOTE_SECONDS
from .tell_browser import named
from .tells import TELLS


def guide_pages(channel_id, emojis=None):
    """[(title, text)], one per page."""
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
⚠️ **Not every clue is accurate.**

🕵️ **Detective** (secret): while alive, the detective gives a clue every other round, and it is always right. \
On the rounds in between, the detective is preparing the next one. When the detective dies, their clues are \
listed and a suspect shortlist appears. After that, a clue comes every round, but it's only {LUCK_ACCURACY:.0%} \
accurate, and every two rounds the unchecked ones are confirmed true or false.

🩺 **Medic** (secret): protects one cousin each night without knowing who the murderer is, so it can be \
anyone, including the medic or the murderer. If the murderer goes after that cousin, nobody dies.

Roles are revealed when that cousin leaves, and at the end.

**Before each vote** you can see who accused who that round, and press **👉 Accusation history** (under the clues), **🎭 Review tells**, **📊 Likeliest suspects** \
(clues only, not tells) and, once the detective is gone, **🕵️ Detective's shortlist**.

**Commands:** `/stopmm` ends a game early. `/mmgamelogs` replays past games."""
    tells = ("The murderer has a habit they only have while they're the murderer. The cousins don't know "
             "about these, but you can use them.\n\n"
             + "\n\n".join(f"{named(n, emojis or {})}: {TELLS[n]}" for n in NAMES))
    return [("📖 How to play", how), ("🔎 Clues and roles", clues), ("🎭 Murderer tells", tells)]


class GuideView(discord.ui.View):
    """The guide as one message, with arrows to turn the pages."""

    def __init__(self, pages):
        super().__init__(timeout=600)
        self.pages, self.page = pages, 0
        self.back = discord.ui.Button(emoji="⬅", style=discord.ButtonStyle.secondary)
        self.forward = discord.ui.Button(emoji="➡", style=discord.ButtonStyle.secondary)
        self.back.callback = self.previous
        self.forward.callback = self.following
        self.add_item(self.back)
        self.add_item(self.forward)
        self.update()

    def update(self):
        self.back.disabled = self.page == 0
        self.forward.disabled = self.page == len(self.pages) - 1

    def embed(self):
        title, text = self.pages[self.page]
        embed = discord.Embed(title=title, description=text)
        embed.set_footer(text=f"Page {self.page + 1} of {len(self.pages)}")
        return embed

    async def turn(self, interaction, step):
        self.page = max(0, min(self.page + step, len(self.pages) - 1))
        self.update()
        await interaction.response.edit_message(embed=self.embed(), view=self)

    async def previous(self, interaction):
        await self.turn(interaction, -1)

    async def following(self, interaction):
        await self.turn(interaction, 1)
