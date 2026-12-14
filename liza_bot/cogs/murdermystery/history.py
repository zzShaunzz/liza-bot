"""Tidying the game channel and reading past games."""
import logging
import re

import discord

from .cast import NAMES

log = logging.getLogger("murdermystery")

RESULT_MARKS = ("Case closed!", "## 🩸 The murderer wins", "📊 Game stats")
STORY_STARTS = ("━", "# 🔪 Murder Mystery", "**How to play:**", "## Round ", "## 🕯️ Round", "**Who's left**",
                "### 📖", "### 💬", "### 🗯️", "### 🌑", "### 🧾", "### 🕵️", "### 🔎", "### 🔍", "### 🏆", "### 🗳️", "🗳️", "🔒", "🗣️", "🙋", "🔍 Studying how everyone talks", "⚠️ Something went wrong, so this game")
SPOKEN = re.compile(r"^[​\s]*(?:<a?:\w+:\d+> |:\w+: )?\*\*(?:%s)\*\*(?::|\n>| is thrown out)" % "|".join(NAMES))


def is_result(text):
    return any(mark in text for mark in RESULT_MARKS)


def is_story(text):
    """True only for game chatter, so other bot messages in the channel are left alone."""
    if is_result(text):
        return False
    return (text.startswith(STORY_STARTS) or "started a murder mystery!" in text
            or SPOKEN.match(text) is not None)


async def delete_all(messages):
    """Delete the bot's own messages one by one (needs no special permission)."""
    removed = 0
    for message in messages:
        try:
            await message.delete()
            removed += 1
        except discord.NotFound:
            pass
        except discord.HTTPException as e:
            log.warning("Could not delete a game message: %s", e)
    return removed


STAT_ROW = re.compile(r"^(?:👑|•) <@!?(\d+)>: (\d+)/(\d+) correct", re.MULTILINE)


async def read_past_results(channel, me):
    """Every finished game's results, read back from the stats messages left in the channel.

    Returns a list of {user_id: (correct_votes, total_votes)}, one per game.
    """
    games = []
    async for message in channel.history(limit=None):
        if message.author.id == me.id and "📊 Game stats" in message.content:
            rows = {int(u): (int(c), int(v)) for u, c, v in STAT_ROW.findall(message.content)}
            if rows:
                games.append(rows)
    return games


async def clear_old_games(channel, me, scores, limit=3000):
    """Save leftover games to the log, then delete their story messages."""
    old = []
    async for message in channel.history(limit=limit):
        if message.author.id == me.id and (is_story(message.content) or is_result(message.content)):
            old.append(message)
    old.reverse()

    story, game = [], []
    for message in old:
        text = message.content
        first = text.lstrip("━\u200b\n")        # the title may sit under a divider
        if first.startswith("# 🔪 Murder Mystery"):
            game = []
        game.append(text.lstrip("​\n"))
        if is_story(text):
            story.append(message)
        # a finished game ends with a verdict; keep it in the log once
        if ("Case closed!" in text or "## 🩸 The murderer wins" in text) and game[0].lstrip("━\n").startswith("# 🔪"):
            scores.save_log(channel.guild.id, outcome(text), game, when=message.created_at.timestamp())
            game = []
    return await delete_all(story)


def title_of(transcript):
    """The game's name, from its opening message. Older games didn't have one."""
    found = re.search(r"^# 🔪 Murder Mystery\n## (.+)$", "\n".join(transcript[:3]), re.MULTILINE)
    return found.group(1).strip() if found else None


def outcome(verdict):
    return "Murderer caught" if "Case closed!" in verdict else "Murderer won"


def pages(transcript, size=3900):
    out, page = [], ""
    for entry in transcript:
        entry = entry[:size]
        if page and len(page) + len(entry) + 2 > size:
            out.append(page)
            page = ""
        page += ("\n\n" if page else "") + entry
    return out + [page] if page else out


class LogView(discord.ui.View):
    """Pick a past game, then flip through it. Only the person who asked sees it."""

    def __init__(self, scores, guild, games):
        super().__init__(timeout=600)
        self.scores, self.guild = scores, guild
        self.pages, self.page, self.title = [], 0, ""
        self.names = {number: title_of(scores.log(guild, number)) or f"Game #{number}" for number, _, _ in games}
        self.menu = discord.ui.Select(
            placeholder="Choose a game...",
            options=[
                discord.SelectOption(
                    label=f"#{number} {self.names[number]}"[:100], value=str(number),
                    description=f"{result} · {discord.utils.utcnow().fromtimestamp(ended):%b %d, %Y}")
                for number, ended, result in games
            ],
        )
        self.menu.callback = self.choose
        self.back = discord.ui.Button(emoji="⬅", disabled=True)
        self.back.callback = self.previous
        self.forward = discord.ui.Button(emoji="➡", disabled=True)
        self.forward.callback = self.following
        for item in (self.menu, self.back, self.forward):
            self.add_item(item)

    def embed(self):
        embed = discord.Embed(title=self.title, description=self.pages[self.page])
        embed.set_footer(text=f"Page {self.page + 1} of {len(self.pages)}")
        return embed

    async def show(self, interaction):
        self.back.disabled = self.page == 0
        self.forward.disabled = self.page >= len(self.pages) - 1
        await interaction.response.edit_message(content=None, embed=self.embed(), view=self)

    async def choose(self, interaction):
        number = int(self.menu.values[0])
        self.pages = pages(self.scores.log(self.guild, number)) or ["(empty)"]
        self.page, self.title = 0, f"#{number} {self.names[number]}"
        await self.show(interaction)

    async def previous(self, interaction):
        self.page = max(self.page - 1, 0)
        await self.show(interaction)

    async def following(self, interaction):
        self.page = min(self.page + 1, len(self.pages) - 1)
        await self.show(interaction)
