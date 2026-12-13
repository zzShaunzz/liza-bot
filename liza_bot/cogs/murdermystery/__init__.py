"""Murder mystery game. Loaded by main.py as cogs.murdermystery."""
import asyncio
import logging
import os
import time

import discord
from discord import app_commands
from discord.ext import commands

from .cast import EMOJI
from .game import LINE_DELAY, Game
from .scores import Scores
from .story import Story
from .styles import Styles

log = logging.getLogger("murdermystery")

CHANNEL_ID = 1581479814643195934
MIN_VOTE_SECONDS = 10      # an early finish never closes a vote sooner than this
# True: only the person who started a game, or a moderator (Manage Messages), can /stopmm.
RESTRICT_STOP = True


class VoteView(discord.ui.View):
    def __init__(self, alive, tags, emojis):
        super().__init__(timeout=None)
        self.votes = {}
        self.open = True
        self.ready = set()
        self.done = asyncio.Event()
        self.started = time.monotonic()
        select = discord.ui.Select(
            placeholder="Who is the murderer?",
            options=[discord.SelectOption(label=n, value=n, emoji=emojis.get(n)) for n in alive],
        )

        async def chosen(interaction):
            if not self.open:
                await interaction.response.send_message("Voting has closed.", ephemeral=True)
                return
            pick = select.values[0]
            self.votes[interaction.user.id] = pick
            await interaction.response.send_message(
                f"Your vote: {tags[pick]}. You can change it until time runs out.", ephemeral=True
            )

        select.callback = chosen
        self.add_item(select)

        skip = discord.ui.Button(label="End vote early", emoji="⏩", style=discord.ButtonStyle.secondary)

        async def pressed(interaction):
            user = interaction.user.id
            if not self.open or user not in self.votes:
                await interaction.response.send_message("Pick a suspect first.", ephemeral=True)
                return
            self.ready.add(user)
            waiting = len(set(self.votes) - self.ready)
            text = (f"Waiting for {waiting} other voter(s) to press ⏩." if waiting
                    else "Everyone who voted is ready. Closing shortly.")
            await interaction.response.send_message(text, ephemeral=True)
            self.check_ready()

        skip.callback = pressed
        self.add_item(skip)

    def check_ready(self):
        """Close once every voter is ready, but never before others had a chance to vote."""
        if self.votes and set(self.votes) <= self.ready:
            wait = MIN_VOTE_SECONDS - (time.monotonic() - self.started)
            asyncio.get_running_loop().call_later(max(wait, 0), self.finish)

    def finish(self):
        if self.votes and set(self.votes) <= self.ready:
            self.done.set()


class ChannelIO:
    """How the game talks to the Discord channel."""

    def __init__(self, channel):
        self.channel = channel
        self.emojis = {}
        server = {e.name.lower(): e for e in channel.guild.emojis}
        for name, wanted in EMOJI.items():
            if wanted.lower() in server:
                self.emojis[name] = server[wanted.lower()]
            else:
                log.warning("Server emoji :%s: not found", wanted)

    def tag(self, name):
        emoji = self.emojis.get(name)
        return f"{emoji} **{name}**" if emoji else f"**{name}**"

    async def say(self, text):
        # Only ping people the game mentions on purpose; never @everyone or roles.
        allowed = discord.AllowedMentions(everyone=False, roles=False, users=True)
        await self.channel.send(text[:2000], allowed_mentions=allowed)

    async def dialogue(self, lines):
        """Grow one message line by line, with exactly one blank line between speakers."""
        message, text = None, ""
        quiet = discord.AllowedMentions.none()
        for name, line in lines:
            async with self.channel.typing():
                await asyncio.sleep(LINE_DELAY / 2)
            entry = f"{self.tag(name)}: {line}"
            if message and len(text) + len(entry) + 2 <= 2000:
                text += "\n\n" + entry
                await message.edit(content=text, allowed_mentions=quiet)
            else:
                # Discord trims leading blank lines, so an invisible character keeps the gap
                text = ("\u200b\n" if message else "") + entry
                message = await self.channel.send(text[:2000], allowed_mentions=quiet)

    async def vote(self, alive, seconds):
        view = VoteView(alive, {n: self.tag(n) for n in alive}, self.emojis)
        closes = int(discord.utils.utcnow().timestamp()) + seconds
        message = await self.channel.send(f"🗳️ **Vote now!** Voting closes <t:{closes}:R>, or sooner if every voter presses ⏩.", view=view)
        try:
            await asyncio.wait_for(view.done.wait(), timeout=seconds)
        except asyncio.TimeoutError:
            pass
        finally:
            view.open = False
            view.stop()
            try:
                await message.edit(content="🗳️ Voting closed.", view=None)
            except discord.HTTPException:
                pass
        return dict(view.votes)


class MurderMystery(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.scores = Scores(os.path.join(os.getenv("DATA_DIR", "."), "murdermystery_leaderboard.db"))
        self.story = Story()
        self.styles = Styles(os.path.join(os.getenv("DATA_DIR", "."), "murdermystery_styles.json"))
        self.task = None        # the running game, if any
        self.starter = None

    async def cog_unload(self):
        if self.running():
            self.task.cancel()
        self.scores.db.close()

    async def chat_styles(self, channel):
        if os.getenv("MM_CHAT_STYLE", "on").lower() == "off":
            return {}
        if self.styles.stale():
            try:
                await channel.send("🔍 Studying how everyone talks... (up to a minute, about once a week)")
                await asyncio.wait_for(self.styles.refresh(channel.guild, self.story), timeout=60)
            except Exception:
                log.exception("Could not learn chat styles; using the default personalities")
        return self.styles.notes

    def running(self):
        return self.task is not None and not self.task.done()

    async def play(self, channel):
        io = ChannelIO(channel)
        try:
            game = Game(io, self.story, styles=await self.chat_styles(channel))
            await game.run()
            self.scores.add_game(channel.guild.id, game.results())
            await game.io.say(game.stats() + "\n\nSee all-time rankings with `/mmleaderboard`.")
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("Game crashed")
            try:
                await channel.send("⚠️ Something went wrong, so this game has ended. No points were counted.")
            except discord.HTTPException:
                pass

    @app_commands.command(name="murdermystery", description="Start a murder mystery game")
    @app_commands.guild_only()
    async def murdermystery(self, interaction: discord.Interaction):
        if interaction.channel_id != CHANNEL_ID:
            await interaction.response.send_message(f"Games only run in <#{CHANNEL_ID}>.", ephemeral=True)
            return
        if self.running():
            await interaction.response.send_message("A game is already running.", ephemeral=True)
            return
        perms = interaction.app_permissions
        if not (perms.view_channel and perms.send_messages):
            await interaction.response.send_message(
                "I need View Channel and Send Messages permission here.", ephemeral=True
            )
            return
        # Claim the game slot before any await, so two people can't start at once.
        self.starter = interaction.user.id
        self.task = asyncio.create_task(self.play(interaction.channel))
        await interaction.response.send_message(f"{interaction.user.mention} started a murder mystery! 🕵️")


    @app_commands.command(name="stopmm", description="End the running murder mystery early")
    @app_commands.guild_only()
    async def stopmm(self, interaction: discord.Interaction):
        if not self.running():
            await interaction.response.send_message("No game is running.", ephemeral=True)
            return
        is_mod = interaction.permissions.manage_messages
        if RESTRICT_STOP and interaction.user.id != self.starter and not is_mod:
            await interaction.response.send_message(
                "Only the person who started the game or a moderator can stop it.", ephemeral=True
            )
            return
        self.task.cancel()
        await interaction.response.send_message("🛑 The game has been stopped. No points were counted.")


    @app_commands.command(name="mmleaderboard", description="Top murder mystery detectives in this server")
    @app_commands.guild_only()
    async def mmleaderboard(self, interaction: discord.Interaction):
        rows = self.scores.top(interaction.guild_id)
        if not rows:
            await interaction.response.send_message("No scores yet. Start a game with `/murdermystery`!")
            return
        medals = ["🥇", "🥈", "🥉"]
        lines = []
        for i, (user, points, votes, games) in enumerate(rows):
            place = medals[i] if i < 3 else f"**{i + 1}.**"
            lines.append(
                f"{place} <@{user}>: **{points}** pts ({round(100 * points / votes)}% accurate, {games} games)"
            )
        embed = discord.Embed(title="🕵️ Detective Leaderboard", description="\n".join(lines))
        await interaction.response.send_message(embed=embed)


async def setup(bot):
    await bot.add_cog(MurderMystery(bot))
