"""Murder mystery game. Loaded by main.py as cogs.murdermystery."""
import asyncio
import re
import logging
import os
import time

import discord
from discord import app_commands
from discord.ext import commands

from cogs.openrouter import AIError, chat

from .cast import EMOJI, NAMES
from .game import DIVIDER, LINE_DELAY, ROW_PACE, Game
from .guide import GuideView, guide_pages
from .history import LogView, clear_old_games, delete_all, outcome, read_past_results, title_of
from .lock import ChatLock, recover
from .scores import Scores
from .story import SYSTEM, Story
from .styles import Styles
from .tell_browser import note_button, server_emojis, tells_button

log = logging.getLogger("murdermystery")

CHANNEL_ID = 1581479814643195934
CLEANUP_DELAY = 45         # seconds to read the ending before the story is deleted
MIN_VOTE_SECONDS = 15      # an early finish never closes a vote sooner than this
EARLY_GRACE = 8            # after everyone is ready, wait this long so a late voter can still join in
MIN_DISCUSS_SECONDS = 8    # a skipped discussion never ends sooner than this
DISCUSS_GRACE = 3          # after everyone has pressed skip, wait this long in case someone new starts talking
# True: only the person who started a game, or a moderator (Manage Messages), can /stopmm.
RESTRICT_STOP = True
TEST_PROMPT = ("Write a 6-line chat between Jill and Kate about snacks. "
               "Format exactly, one per line, nothing else:\nName: what they say")


class VoteView(discord.ui.View):
    def __init__(self, alive, tags, emojis, expected=(), shortlist=None, suspects=None):
        super().__init__(timeout=None)
        self.votes = {}
        self.open = True
        self.ready = set()
        self.expected = set(expected)   # players who took part earlier: the vote can't end until they have voted
        self.done = asyncio.Event()
        self.started = time.monotonic()
        self.message = None             # set by ChannelIO.vote, so the countdown can be shown
        self.base_text = ""
        self.announced = False
        self.edits = set()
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
            if self.announced and not self.everyone_ready():
                self.announce(self.base_text, closing=False)    # a late voter joined, so the countdown is off

        select.callback = chosen
        select.add_option(label="Skip", value="skip", emoji="⏭️", description="Don't accuse anyone this round")
        self.add_item(select)

        skip = discord.ui.Button(label="End vote early", emoji="⏩", style=discord.ButtonStyle.secondary)

        async def pressed(interaction):
            user = interaction.user.id
            if not self.open or user not in self.votes:
                await interaction.response.send_message("Pick a suspect first.", ephemeral=True)
                return
            self.ready.add(user)
            waiting = len(set(self.votes) - self.ready)
            missing = len(self.expected - set(self.votes))
            if waiting or missing:
                parts = []
                if waiting:
                    parts.append(f"{waiting} voter(s) to press ⏩")
                if missing:
                    parts.append(f"{missing} player(s) who haven't voted yet")
                text = "Waiting for " + " and ".join(parts) + "."
            else:
                text = "Everyone is ready. Closing shortly."
            await interaction.response.send_message(text, ephemeral=True)
            self.check_ready()

        skip.callback = pressed
        self.add_item(skip)
        self.add_item(tells_button(list(alive), emojis))
        if shortlist:
            self.add_item(note_button("Detective's shortlist", "🕵️", shortlist))
        if suspects:
            self.add_item(note_button("Likeliest suspects", "📊", suspects))

    def everyone_ready(self):
        """Every voter pressed ⏩, and so did every player who voted in earlier rounds."""
        return bool(self.votes) and set(self.votes) <= self.ready and self.expected <= set(self.votes)

    def announce(self, text, closing=True):
        """Show the countdown (or put the normal text back) on the vote message."""
        self.announced = closing
        if self.message is not None:
            task = asyncio.get_running_loop().create_task(self.edit(text))
            self.edits.add(task)
            task.add_done_callback(self.edits.discard)

    async def edit(self, text):
        try:
            if self.open:
                await self.message.edit(content=text)
        except discord.HTTPException:
            pass

    def check_ready(self):
        """Close early only when everyone is ready, after a grace period for anyone still deciding."""
        if not self.everyone_ready():
            return
        wait = max(MIN_VOTE_SECONDS - (time.monotonic() - self.started), EARLY_GRACE)
        asyncio.get_running_loop().call_later(wait, self.finish)
        self.announce(f"⏩ Everyone who voted is ready. Closing in {int(wait)} seconds. "
                      "Haven't voted yet? Pick a suspect now!")

    def finish(self):
        if self.everyone_ready():       # a new voter since then cancels it
            self.done.set()


class DiscussView(discord.ui.View):
    """The short discussion before each vote. It can be skipped, but never over someone who is still talking."""

    def __init__(self, expected=(), alive=(), emojis=None, shortlist=None, suspects=None):
        super().__init__(timeout=None)
        self.expected = set(expected)   # starters, joined players, earlier voters, and anyone who talks this round
        self.pressed = set()
        self.open = True
        self.done = asyncio.Event()
        self.started = time.monotonic()
        self.message = None
        self.base_text = ""
        self.announced = False
        self.edits = set()
        skip = discord.ui.Button(label="Skip discussion", emoji="⏩", style=discord.ButtonStyle.secondary)

        async def pressed(interaction):
            if not self.open:
                await interaction.response.send_message("The discussion is over.", ephemeral=True)
                return
            self.expected.add(interaction.user.id)
            self.pressed.add(interaction.user.id)
            waiting = len(self.expected - self.pressed)
            text = (f"Waiting for {waiting} more player(s) to skip." if waiting
                    else "Everyone is ready. Skipping shortly.")
            await interaction.response.send_message(text, ephemeral=True)
            self.check_ready()

        skip.callback = pressed
        self.add_item(skip)
        self.add_item(tells_button(list(alive), emojis))
        if shortlist:
            self.add_item(note_button("Detective's shortlist", "🕵️", shortlist))
        if suspects:
            self.add_item(note_button("Likeliest suspects", "📊", suspects))

    def everyone_ready(self):
        return bool(self.pressed) and self.expected <= self.pressed

    def note_speaker(self, user_id):
        """Someone started talking, so they must agree to skip too."""
        self.expected.add(user_id)
        if self.announced and not self.everyone_ready():
            self.announce(self.base_text, closing=False)

    def announce(self, text, closing=True):
        self.announced = closing
        if self.message is not None:
            task = asyncio.get_running_loop().create_task(self.edit(text))
            self.edits.add(task)
            task.add_done_callback(self.edits.discard)

    async def edit(self, text):
        try:
            if self.open:
                await self.message.edit(content=text)
        except discord.HTTPException:
            pass

    def check_ready(self):
        if not self.everyone_ready():
            return
        wait = max(MIN_DISCUSS_SECONDS - (time.monotonic() - self.started), DISCUSS_GRACE)
        asyncio.get_running_loop().call_later(wait, self.finish)
        self.announce(f"⏩ Everyone who is talking wants to skip. Moving on in {int(wait)} seconds...")

    def finish(self):
        if self.everyone_ready():
            self.done.set()


class JoinView(discord.ui.View):
    """Players press this so votes and discussions wait for them."""

    def __init__(self, joined):
        super().__init__(timeout=None)
        self.joined = joined
        button = discord.ui.Button(label="I'm playing", emoji="🙋", style=discord.ButtonStyle.success)

        async def pressed(interaction):
            first = interaction.user.id not in self.joined
            self.joined.add(interaction.user.id)
            await interaction.response.send_message(
                "You're in! Votes won't end early until you've voted." if first else "You're already in.",
                ephemeral=True,
            )

        button.callback = pressed
        self.add_item(button)


class ChannelIO:
    """How the game talks to the Discord channel."""

    def __init__(self, channel, starter=None):
        self.channel = channel
        self.starter = starter      # counts as a player, so the vote can't end before they have voted
        self.lock = ChatLock(channel)
        self.alive = list(NAMES)    # who is still in, for the tells list
        self.shortlist = None       # the detective's case file, once they're gone
        self.suspects = None        # who the clues point at, for the button before voting
        self.joined = set()         # players who pressed "I'm playing"
        self.spoke = set()          # members who talked during a discussion
        self.discussing = False
        self.discuss_view = None
        self.join_view = None
        self.story_messages = []    # deleted when the game ends
        self.transcript = []        # everything said, for /mmgamelogs
        self.verdict = ""
        self.emojis = server_emojis(channel.guild)
        for name, wanted in EMOJI.items():
            if name not in self.emojis:
                log.warning("Server emoji :%s: not found", wanted)

    def tag(self, name):
        emoji = self.emojis.get(name)
        return f"{emoji} **{name}**" if emoji else f"**{name}**"

    async def say(self, text, keep=False):
        # Only ping people the game mentions on purpose; never @everyone or roles.
        allowed = discord.AllowedMentions(everyone=False, roles=False, users=True)
        message = await self.channel.send(text[:2000], allowed_mentions=allowed)
        self.transcript.append(text[:2000])
        if not keep:
            self.story_messages.append(message)

    async def reveal(self, header, text, pause):
        """Post a message one sentence at a time by editing it, so it can be read at a natural pace."""
        allowed = discord.AllowedMentions(everyone=False, roles=False, users=True)
        sentences = re.split(r"(?<=[.!?])\s+", " ".join(text.split()))
        shown = [sentences[0]]
        message = await self.channel.send(f"{header}\n{shown[0]}"[:2000], allowed_mentions=allowed)
        self.story_messages.append(message)
        for sentence in sentences[1:]:
            await pause(min(4.5, max(1.5, 0.04 * len(shown[-1]))))     # time to read the last sentence
            shown.append(sentence)
            try:
                await message.edit(content=f"{header}\n{' '.join(shown)}"[:2000])
            except discord.HTTPException:
                await self.say(" ".join(sentences[len(shown) - 1:]))   # editing failed: post the rest instead
                break
        self.transcript.append(f"{header}\n{' '.join(sentences)}"[:2000])

    async def reveal_rows(self, header, rows, pause, pace, keep=False, view=None):
        """Post a section, then add to it a line at a time by editing it."""
        allowed = discord.AllowedMentions.none()
        full = "\n".join([header, *rows])[:2000]
        message = None
        for count, row in enumerate(rows, 1):
            if not row.strip() or row.startswith("━") or row == "\u200b":
                continue                                    # blank lines and dividers come with the next line
            text = "\n".join([header, *rows[:count]])[:2000]
            try:
                if message is None:
                    message = await self.channel.send(text, allowed_mentions=allowed,
                                                      **({"view": view} if view else {}))
                    if not keep:
                        self.story_messages.append(message)
                else:
                    await message.edit(content=text)
            except discord.HTTPException:
                if message is None:
                    raise
                await message.edit(content=full)            # show the rest in one go
                break
            if count < len(rows):
                await pause(pace)
        self.transcript.append(full)

    async def final_rows(self, header, rows, pause, pace):
        """A results message that fills in gradually and stays after the game."""
        self.verdict = self.verdict or "\n".join([header, *rows])
        await self.reveal_rows(header, rows, pause, pace, keep=True)

    def typing(self):
        return self.channel.typing()

    async def final(self, text):
        self.verdict = self.verdict or text
        await self.say(text, keep=True)

    async def dialogue(self, lines):
        """One message per speaker, each starting with a blank line. Nothing is edited."""
        for name, line in lines:
            async with self.channel.typing():   # longer lines take a little longer, never more than half of LINE_DELAY
                await asyncio.sleep(min(LINE_DELAY / 2, 0.8 + 0.03 * len(line)))
            # Discord trims leading blank lines, so an invisible character keeps the gap
            text = f"\u200b\n{self.tag(name)}\n> {line}"
            message = await self.channel.send(text[:2000], allowed_mentions=discord.AllowedMentions.none())
            self.story_messages.append(message)
            self.transcript.append(text.lstrip("\u200b\n"))

    def note_view(self, label, emoji, text):
        """A button, shown under a message, that privately shows some text."""
        view = discord.ui.View(timeout=1800)
        view.add_item(note_button(label, emoji, text))
        return view

    async def open_join(self):
        """Post the join button. Anyone who presses it is counted when deciding if a vote can end early."""
        self.join_view = JoinView(self.joined)
        message = await self.channel.send(
            f"{DIVIDER}\n🙋 **Playing?** Press the button so votes and discussions wait for you. "
            "You can join any time before the first vote.", view=self.join_view)
        self.story_messages.append(message)

    def note_speaker(self, user_id):
        if self.discussing:
            self.spoke.add(user_id)
            if self.discuss_view is not None:
                self.discuss_view.note_speaker(user_id)

    async def discuss(self, seconds, expected=()):
        """Open the chat for a short member discussion, then close it again. Returns everyone who has talked so far."""
        expected = set(expected) | self.joined | ({self.starter} if self.starter else set())
        view = DiscussView(expected, self.alive, self.emojis, self.shortlist, self.suspects)
        closes = int(discord.utils.utcnow().timestamp()) + seconds
        text = (f"{DIVIDER}\n🗣️ **Discussion time!** Chat is open until <t:{closes}:R>. Talk it over before the vote. "
                "Skipping needs everyone who has joined or spoken to press ⏩.")
        await self.lock.release()                       # members can type now
        message = await self.channel.send(text, view=view)
        view.message, view.base_text = message, text
        self.story_messages.append(message)
        self.discuss_view, self.discussing = view, True
        try:
            await asyncio.wait_for(view.done.wait(), timeout=seconds)
        except asyncio.TimeoutError:
            pass
        finally:
            self.discussing, self.discuss_view = False, None
            view.open = False
            view.stop()
            await self.lock.engage()                    # and closed again
            try:
                await message.edit(content=f"{DIVIDER}\n🗣️ Discussion over. Time to vote!", view=None)
            except discord.HTTPException:
                pass
        return set(self.spoke)

    def close(self):
        if self.join_view is not None:
            self.join_view.stop()

    async def vote(self, alive, seconds, expected=()):
        expected = set(expected) | self.joined | ({self.starter} if self.starter else set())
        view = VoteView(alive, {**{n: self.tag(n) for n in alive}, "skip": "**Skip**"}, self.emojis, expected, self.shortlist, self.suspects)
        closes = int(discord.utils.utcnow().timestamp()) + seconds
        text = f"{DIVIDER}\n🗳️ **Vote now!** Voting closes <t:{closes}:R>, or sooner once everyone has voted and pressed ⏩."
        message = await self.channel.send(text, view=view)
        view.message, view.base_text = message, text
        self.story_messages.append(message)
        try:
            await asyncio.wait_for(view.done.wait(), timeout=seconds)
        except asyncio.TimeoutError:
            pass
        finally:
            view.open = False
            view.stop()
            try:
                await message.edit(content=f"{DIVIDER}\n🗳️ Voting closed.", view=None)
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
        self.io = None          # the running game's channel helper
        self.starter = None
        self.last_features = []     # item categories of the previous game
        self.startup = None
        self.cleanups = set()
        self.restored = False       # True once the leaderboard has been checked against the channel
        self.restoring = asyncio.Lock()

    async def cog_unload(self):
        if self.running():
            self.task.cancel()
        if self.startup:
            self.startup.cancel()
        self.scores.db.close()

    @commands.Cog.listener()
    async def on_ready(self):
        if self.startup is None:    # on_ready can fire again after reconnects
            self.startup = asyncio.create_task(self.prepare())

    async def prepare(self):
        """Once per start: clear leftover games, then learn chat styles if not saved."""
        channel = self.bot.get_channel(CHANNEL_ID)
        if not channel:
            log.warning("Game channel not found")
            return
        await self.restore_leaderboard(channel)
        try:
            if not self.running():
                await self.reopen_if_stuck(channel)
        except Exception:
            log.exception("Could not check the chat lock")
            return                  # keep the lock message: it's needed to try again
        try:
            if not self.running():
                removed = await clear_old_games(channel, self.bot.user, self.scores)
                log.info("Removed %d old game messages", removed)
        except Exception:
            log.exception("Could not clear old games")
        try:
            await self.learn(channel.guild)
        except Exception:
            log.exception("Could not learn chat styles")

    async def restore_leaderboard(self, channel):
        """If the saved leaderboard was wiped by a redeploy, rebuild it from the channel's game stats."""
        async with self.restoring:
            if self.restored or channel is None:
                return
            try:
                guild = channel.guild.id
                if not self.scores.has_scores(guild):
                    games = await read_past_results(channel, self.bot.user)
                    for results in games:
                        self.scores.add_game(guild, results)
                    log.info("Leaderboard rebuilt from %d past games", len(games))
                self.restored = True
            except Exception:
                log.exception("Could not rebuild the leaderboard")

    async def reopen_if_stuck(self, channel):
        """If the bot died during a game, the channel may still be locked. Open it again."""
        if await recover(channel, self.bot.user):
            log.info("Chat lock from an interrupted game was removed")
            return True
        return False

    @commands.Cog.listener()
    async def on_message(self, message):
        """Anyone who talks during a discussion counts as a player, so votes wait for them."""
        if self.io and message.channel.id == CHANNEL_ID and not message.author.bot:
            self.io.note_speaker(message.author.id)

    async def learn(self, guild, relearn=False):
        if os.getenv("MM_CHAT_STYLE", "on").lower() != "off":
            await self.styles.ensure(guild, self.story, relearn=relearn)

    def chat_styles(self, guild):
        """Saved notes, instantly. Anything missing is filled in quietly in the background."""
        if os.getenv("MM_CHAT_STYLE", "on").lower() == "off":
            return {}
        if self.styles.missing():
            self.in_background(self.learn(guild))
        return self.styles.notes

    def in_background(self, job):
        task = asyncio.create_task(job)
        self.cleanups.add(task)
        task.add_done_callback(self.cleanups.discard)

    def running(self):
        return self.task is not None and not self.task.done()

    async def play(self, channel, opening=None):
        io = ChannelIO(channel, self.starter)
        self.io = io
        try:
            await self.restore_leaderboard(channel)     # before this game adds to it
            try:
                await self.reopen_if_stuck(channel)     # never save a leftover lock as "normal"
            except discord.HTTPException as e:
                log.warning("Could not clear an old chat lock: %s", e)
                io.lock.failed = True
            if not await io.lock.engage():
                await io.say("⚠️ I couldn't lock this channel (I need **Manage Permissions** here), "
                             "so please keep chat quiet while the game runs.")
            guild = channel.guild.id
            taken = {title_of(self.scores.log(guild, number)) for number, _, _ in self.scores.recent_logs(guild, 200)}
            game = Game(io, self.story, styles=self.chat_styles(channel.guild), avoid=self.last_features,
                        taken=taken)
            self.last_features = game.features
            await game.run()
            self.scores.add_game(channel.guild.id, game.results())
            header, *rows = game.stats().split("\n")
            await io.final_rows(f"{DIVIDER}\n{header}", rows + [
                "", "See all-time rankings with `/mmleaderboard`, or the full story with `/mmgamelogs`."],
                game.pause, ROW_PACE)
            self.scores.save_log(channel.guild.id, outcome(io.verdict), io.transcript)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("Game crashed")
            try:
                await io.say("⚠️ Something went wrong, so this game has ended. No points were counted.", keep=True)
            except discord.HTTPException:
                pass
        finally:
            self.io = None
            io.close()
            try:
                # chat opens again, whatever way the game ended; a second stop can't interrupt it
                await asyncio.shield(io.lock.finish())
            except Exception:
                log.exception("Could not reopen chat")
            self.in_background(self.tidy(io, opening))

    async def tidy(self, io, opening):
        """Remove the story, leaving only the results."""
        await asyncio.sleep(CLEANUP_DELAY)
        messages = list(io.story_messages)
        if opening:
            try:
                messages.append(await opening.original_response())
            except discord.HTTPException:
                pass
        await delete_all(messages)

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
        self.task = asyncio.create_task(self.play(interaction.channel, interaction))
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
        if self.task.cancelling():
            await interaction.response.send_message("The game is already stopping.", ephemeral=True)
            return
        self.task.cancel()
        await interaction.response.send_message("🛑 The game has been stopped. No points were counted.")


    @app_commands.command(name="mmleaderboard", description="Top murder mystery detectives in this server")
    @app_commands.guild_only()
    async def mmleaderboard(self, interaction: discord.Interaction):
        await interaction.response.defer()          # rebuilding after a redeploy can take a moment
        channel = self.bot.get_channel(CHANNEL_ID)
        if channel is not None and channel.guild.id == interaction.guild_id:
            await self.restore_leaderboard(channel)
        rows = self.scores.top(interaction.guild_id)
        if not rows:
            await interaction.followup.send("No scores yet. Start a game with `/murdermystery`!")
            return
        medals = ["🥇", "🥈", "🥉"]
        lines = []
        for i, (user, points, votes, games) in enumerate(rows):
            place = medals[i] if i < 3 else f"**{i + 1}.**"
            lines.append(
                f"{place} <@{user}>: **{points}** pts ({round(100 * points / votes)}% accurate, {games} games)"
            )
        embed = discord.Embed(title="🕵️ Detective Leaderboard", description="\n".join(lines))
        await interaction.followup.send(embed=embed)


    @app_commands.command(name="mmguide", description="How to play the murder mystery")
    @app_commands.guild_only()
    async def mmguide(self, interaction: discord.Interaction):
        view = GuideView(guide_pages(CHANNEL_ID, server_emojis(interaction.guild)))
        await interaction.response.send_message(embed=view.embed(), view=view, ephemeral=True)

    @app_commands.command(name="mmgamelogs", description="Read past murder mystery games")
    @app_commands.guild_only()
    async def mmgamelogs(self, interaction: discord.Interaction):
        games = self.scores.recent_logs(interaction.guild_id)
        if not games:
            await interaction.response.send_message("No finished games are logged yet.", ephemeral=True)
            return
        view = LogView(self.scores, interaction.guild_id, games)
        await interaction.response.send_message("🗂️ Past games:", view=view, ephemeral=True)

    @commands.command(name="mmunlock")
    @commands.has_permissions(manage_channels=True)
    async def mmunlock(self, ctx):
        """Open the game channel's chat again if a game left it locked."""
        if self.running():
            await ctx.send("A game is running right now. Use `/stopmm` to end it first.")
            return
        channel = self.bot.get_channel(CHANNEL_ID)
        if channel is None:
            await ctx.send("I can't find the game channel.")
            return
        try:
            restored = await self.reopen_if_stuck(channel)
        except discord.HTTPException as e:
            await ctx.send(f"❌ I couldn't change the channel's permissions: `{e}`")
            return
        if restored:
            await ctx.send("🔓 The channel's chat settings are back to how they were before the game.")
        else:
            await ctx.send("I have no saved settings to restore, so I left the channel alone. If people can't "
                           "talk there, turn **Send Messages** back on in the channel's permissions.")

    @commands.command(name="mmtest")
    @commands.has_permissions(manage_messages=True)
    async def mmtest(self, ctx):
        """Check whether the AI can write game dialogue right now."""
        await ctx.send("🧪 Asking the AI for a test conversation...")
        started = time.monotonic()
        try:
            if self.story.client is None:
                text = await chat([{"role": "system", "content": SYSTEM},
                                   {"role": "user", "content": TEST_PROMPT}],
                                  timeout=30.0, deadline=60.0, max_tokens=2500)
            else:
                text = await self.story._ask(TEST_PROMPT)
        except AIError as e:
            reasons = "\n".join(e.tried) or str(e)
            await ctx.send(f"❌ No AI dialogue, so games would use the backup lines.\n```{reasons[:1700]}```")
            return
        count = len(self.story.parse(text, ["Jill", "Kate"]))
        verdict = "✅ AI dialogue works" if count >= 4 else "⚠️ The AI answered, but not in a usable format"
        await ctx.send(f"{verdict}: {count} lines in {time.monotonic() - started:.0f}s.")

    @commands.command(name="mmrelearn")
    @commands.has_permissions(manage_messages=True)
    async def mmrelearn(self, ctx):
        """Read chat history again and rebuild the saved styles."""
        await ctx.send("🔍 Reading chat history again. This can take a few minutes.")
        await self.learn(ctx.guild, relearn=True)
        await ctx.send(f"✅ Learned styles for {len(self.styles.notes)} of 10 characters.")


async def setup(bot):
    await bot.add_cog(MurderMystery(bot))
