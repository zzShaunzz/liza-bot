import discord
from discord.ext import commands
from discord import app_commands
import re, asyncio, hashlib, os
from flask import Flask
from threading import Thread
from dotenv import load_dotenv
import sys
import logging

# 🧠 Logging setup for container visibility
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler()]
)
logger = logging.getLogger(__name__)

# 🔒 Load environment variables
load_dotenv()
TOKEN = os.getenv("DISCORD_BOT_TOKEN")
APPLICATION_ID = os.getenv("APPLICATION_ID")
if not TOKEN or not APPLICATION_ID:
    logger.error("❌ DISCORD_BOT_TOKEN or APPLICATION_ID is missing.")
    sys.exit(1)

# 🌐 Flask keep_alive
app = Flask("keep_alive")

@app.route("/")
def home():
    return "Bot is alive!"

def keep_alive():
    # daemon=True: if the bot crashes, the process exits so the host can restart it
    Thread(target=lambda: app.run(host="0.0.0.0", port=8080), daemon=True).start()

# 🤖 Bot & Intents
intents = discord.Intents.default()
intents.message_content = intents.messages = intents.reactions = intents.guilds = True
intents.members = True

class MyBot(commands.Bot):
    async def setup_hook(self):
        keep_alive()
        await load_cogs(self)
        try:
            synced = await self.tree.sync()
            names = ", ".join(sorted(c.name for c in synced))
            logging.info(f"🌐 Synced {len(synced)} slash commands: {names}")
        except Exception:
            logging.exception("⚠️ Failed to sync slash commands")

bot = MyBot(
    command_prefix=["!", "/"],
    intents=intents,
    application_id=int(APPLICATION_ID)
)
tree = bot.tree

# 🔧 Configs
SOURCE_CHANNEL_ID = 1196349674139963485
TARGET_CHANNEL_ID = 1398892088984076368
TROUBLESHOOT_CHANNEL_ID = 1399117366926770267
STARBOARD_CHANNEL_ID = 1398892088984076368  # same channel that media is forwarded to
TRIGGER_EMOJI = "⭐"
HEART_EMOJIS = ["❤️","🧡","💛","💚","💙","💜","🖤","🤍","🤎","💖","💘","💕","💞","💓","💗","💟","❣️","💌"]

# 🔐 Tracking
processed_messages = set()
forwarded_hashes = set()
HASH_ORIGINS, HASH_SOURCE, LOGGED_DUPES = {}, {}, set()
DATA_DIR = os.getenv("DATA_DIR", ".")  # point at a persistent volume to survive redeploys
os.makedirs(DATA_DIR, exist_ok=True)
HASH_FILE = os.path.join(DATA_DIR, "forwarded_hashes.txt")
forward_lock = asyncio.Lock()
starred_messages = set()

if os.path.exists(HASH_FILE):
    with open(HASH_FILE, "r") as f:
        for line in f:
            parts = line.strip().split("|")
            if len(parts) == 3:
                hval, src_id, tgt_id = parts
                forwarded_hashes.add(hval)
                HASH_SOURCE[hval] = src_id
                HASH_ORIGINS[hval] = tgt_id

def save_hash(hval, src, tgt):
    with open(HASH_FILE, "a") as f:
        f.write(f"{hval}|{src}|{tgt}\n")

def extract_media_links(msg):
    patterns = [
        r"https?://drive\.google\.com/[^\s]+",
        r"https?://photos\.app\.goo\.gl/[^\s]+",
        r"https?://(?:www\.)?youtube\.com/watch\?[^\s]+",
        r"https?://(?:www\.)?youtube\.com/shorts/[^\s]+",
        r"https?://youtu\.be/[^\s]+"
    ]
    return [link for p in patterns for link in re.findall(p, msg.content)]

async def compute_hash(attachment: discord.Attachment) -> str:
    data = await attachment.read()
    return hashlib.sha256(data).hexdigest()

async def forward_media(msg: discord.Message):
    # One at a time, so two quick reactions cannot forward the same post twice
    async with forward_lock:
        await _forward_media(msg)

async def _forward_media(msg: discord.Message):
    if msg.id in processed_messages:
        return

    links = extract_media_links(msg)
    target = bot.get_channel(TARGET_CHANNEL_ID)
    trouble = bot.get_channel(TROUBLESHOOT_CHANNEL_ID)
    if not target or not trouble: return

    valid, new_hashes = [], []
    guild_id = msg.guild.id

    for a in msg.attachments:
        if a.filename.lower().endswith(".gif"): continue
        try: hval = await compute_hash(a)
        except: continue
        if hval in forwarded_hashes:
            if hval not in LOGGED_DUPES:
                src = HASH_SOURCE.get(hval, "unknown")
                tgt = HASH_ORIGINS.get(hval, "unknown")
                await trouble.send(
                    f"⚠️ Duplicate: `{a.filename}`\n🔹 [Original](https://discord.com/channels/{guild_id}/{SOURCE_CHANNEL_ID}/{src})\n"
                    f"🔸 [Copy](https://discord.com/channels/{guild_id}/{TARGET_CHANNEL_ID}/{tgt})"
                )
                LOGGED_DUPES.add(hval)
            continue
        valid.append(a)
        new_hashes.append(hval)

    if not valid and not links: return

    try:
        content = "\n".join(links) if links else None
        files = [await a.to_file() for a in valid]
        sent = await target.send(content=content, files=files or None)
    except discord.Forbidden:
        await trouble.send("🚫 Bot lacks permission to post in target channel.")
        return
    except discord.HTTPException as e:
        await trouble.send(f"⚠️ Error while forwarding: `{e}`")
        return
    except Exception as e:
        await trouble.send(f"💥 Unexpected error: `{e}`")
        return

    for h in new_hashes:
        forwarded_hashes.add(h)
        HASH_SOURCE[h] = str(msg.id)
        HASH_ORIGINS[h] = str(sent.id)
        save_hash(h, str(msg.id), str(sent.id))

    processed_messages.add(msg.id)

async def run_cleardupe(channel, guild, trigger=None, processing=None):
    """Delete the bot's own reposts whose attachments all appear in an earlier message."""
    seen, removed, failed = set(), 0, 0
    async for msg in channel.history(limit=1000, oldest_first=True):
        if not msg.attachments:
            continue
        try:
            hashes = [await compute_hash(a) for a in msg.attachments]
        except discord.HTTPException:
            continue
        if msg.author.id == bot.user.id and all(h in seen for h in hashes):
            try:
                await msg.delete()
                removed += 1
            except discord.HTTPException:
                failed += 1
        else:
            seen.update(hashes)

    result = f"✅ Removed {removed} duplicate post(s)."
    if failed:
        result += f" Could not delete {failed}."
    if processing:
        await processing.edit(content=result)
    else:
        await channel.send(result)

@bot.command(name="cleardupe")
@commands.has_permissions(manage_messages=True)
async def cleardupe_legacy(ctx):
    if ctx.channel.id != TARGET_CHANNEL_ID:
        await ctx.send("❌ Run in the target channel.")
        return
    processing = await ctx.send("🛠️ Processing...")
    await run_cleardupe(ctx.channel, ctx.guild, trigger=ctx.message, processing=processing)

@tree.command(name="cleardupe", description="Scan and remove duplicated media")
@app_commands.default_permissions(manage_messages=True)
async def cleardupe_slash(interaction: discord.Interaction):
    trouble = bot.get_channel(TROUBLESHOOT_CHANNEL_ID)

    if not interaction.guild or not interaction.channel or interaction.channel.id != TARGET_CHANNEL_ID:
        await interaction.response.send_message("❌ Run this command in the target channel.", ephemeral=True)
        return

    await interaction.response.defer()
    try:
        sent = await interaction.followup.send("🛠️ Processing...")
        await run_cleardupe(interaction.channel, interaction.guild, processing=sent)
    except Exception as e:
        await trouble.send(f"💥 Error in slash command: `{e}`")
        await interaction.followup.send("⚠️ Something went wrong during processing.")

@bot.command(name="debug")
async def debug_status(ctx):
    embed = discord.Embed(title="🧠 Bot Debug Status", color=0x00FFAA)
    embed.add_field(name="Bot User", value=str(bot.user), inline=False)
    embed.add_field(name="Guild", value=ctx.guild.name if ctx.guild else "DM", inline=False)
    embed.add_field(name="Channel", value=getattr(ctx.channel, "name", "DM"), inline=False)

    zombie_channel_id = os.getenv("ZOMBIE_CHANNEL_ID")
    openrouter_key = any(os.getenv(f"OPENROUTER_API_KEY_{i}") for i in range(1, 8))
    model_name = os.getenv("MODEL", "openrouter/mixtral")

    embed.add_field(name="ZOMBIE_CHANNEL_ID", value=zombie_channel_id or "❌ Not set", inline=False)
    embed.add_field(name="OPENROUTER_API_KEY", value="✅ Loaded" if openrouter_key else "❌ Missing", inline=False)
    embed.add_field(name="MODEL", value=model_name, inline=False)

    zombie_cog = "✅" if "ZombieGame" in bot.cogs else "❌ Not loaded"
    embed.add_field(name="ZombieGame Cog", value=zombie_cog, inline=False)

    await ctx.send(embed=embed)

@bot.event
async def on_raw_reaction_add(payload):
    emoji = str(payload.emoji)
    if payload.channel_id != SOURCE_CHANNEL_ID: return
    if emoji not in HEART_EMOJIS and emoji != TRIGGER_EMOJI: return

    trouble = bot.get_channel(TROUBLESHOOT_CHANNEL_ID)
    channel = bot.get_channel(payload.channel_id)
    if not channel: return
    try: msg = await channel.fetch_message(payload.message_id)
    except discord.NotFound: return

    await forward_media(msg)

    if emoji == TRIGGER_EMOJI and msg.id not in starred_messages:
        starboard = bot.get_channel(STARBOARD_CHANNEL_ID)
        if not starboard: return
        if STARBOARD_CHANNEL_ID == TARGET_CHANNEL_ID and (msg.attachments or extract_media_links(msg)):
            return
        embed = discord.Embed(description=msg.content or "(no text)", color=0xFEE75C)
        embed.set_author(name=msg.author.display_name, icon_url=msg.author.display_avatar.url)
        embed.set_footer(text=f"⭐ added by {payload.member.display_name if payload.member else 'someone'} in #{channel.name}")
        if msg.attachments:
            embed.set_image(url=msg.attachments[0].url)
        try:
            await starboard.send(embed=embed)
            starred_messages.add(msg.id)
        except discord.Forbidden:
            if trouble: await trouble.send("🚫 Can't post to starboard.")

@bot.event
async def on_guild_channel_pins_update(channel, _):
    if channel.id != SOURCE_CHANNEL_ID: return
    async for msg in channel.history(limit=50):
        if msg.type == discord.MessageType.pins_add:
            if msg.reference and msg.reference.message_id:
                try:
                    await forward_media(await channel.fetch_message(msg.reference.message_id))
                except discord.HTTPException as e:
                    logger.warning(f"Could not forward pinned message: {e}")
            try: await msg.delete()
            except discord.Forbidden: pass
        elif msg.pinned:
            await forward_media(msg)

@bot.command(name="syncslash")
@commands.has_permissions(manage_guild=True)
async def sync_slash(ctx):
    """Re-send the slash commands to Discord and show which ones it accepted."""
    try:
        synced = await bot.tree.sync()
    except Exception as e:
        await ctx.send(f"❌ Sync failed: `{type(e).__name__}: {e}`")
        logging.exception("!syncslash failed")
        return
    names = sorted(c.name for c in synced)
    verdict = ("✅ `/mmgamelogs` is registered. If it still doesn't show, restart Discord (Ctrl+R) and wait a minute."
               if "mmgamelogs" in names else
               "⚠️ `/mmgamelogs` is NOT registered, so this build doesn't include it or its cog failed to load.")
    cog = "✅ loaded" if "MurderMystery" in bot.cogs else "❌ not loaded"
    await ctx.send(f"Murder mystery cog: {cog}\nSynced {len(names)} commands: {', '.join(names)}\n{verdict}")

# 🔧 Cog Loader
async def load_cogs(bot: commands.Bot):
    cogs_to_load = [
        "cogs.birthday",
        "cogs.liza_ai",
        "cogs.message",
        "cogs.funfact",
        "cogs.verify",
        "cogs.zombie_game",
        "cogs.message_pull",
        "cogs.murdermystery",
        "cogs.command_list",
    ]

    for cog in cogs_to_load:
        try:
            await bot.load_extension(cog)
            logging.info(f"✅ Loaded {cog}")
        except Exception as e:
            logging.exception(f"❌ Failed to load {cog}: {e}")

# 🏁 Launch Bot
async def main():
    logging.info("🚀 Starting bot...")
    async with bot:
        await bot.start(TOKEN)

if __name__ == "__main__":
    asyncio.run(main())
