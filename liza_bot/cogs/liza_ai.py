import discord
from discord.ext import commands
from discord import app_commands
import re, random
from dotenv import load_dotenv
from cogs.openrouter import AIError, api_keys, chat, models
import logging

load_dotenv()
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

BOT_CHANNEL_ID = 1271294510164607008  # Original Liza channel
COMMAND_CHANNEL_ID = 1451423055426355220  # New channel for !lizaai command

# What Liza says when every model fails
SORRY = {
    401: "Liza's juice box key doesn't work! (Invalid API key) 🔑",
    402: "Liza's juice box is out of juice! (No credits) 🧃",
    429: "Liza drank too much juice too fast! (Rate limited) 🚰",
}

async def liza_reply(prompt):
    text = await chat([{"role": "user", "content": prompt}], temperature=1.1, max_tokens=800)
    return text[:2000]

class LizaAI(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self._processing_ids = set()  # 🛡️ prevents double-processing the same message
        print("[LizaAI] Cog initialized!")
        print(f"[LizaAI] Listening in channels: {BOT_CHANNEL_ID} (mentions) and {COMMAND_CHANNEL_ID} (!lizaai)")
        print(f"[LizaAI] Models to try: {models()}")

    def liza_personality(self, message_content, username):
        moods = [
            "Liza is bouncing on the couch and giggling!",
            "Liza is whispering secrets to her teddy bear.",
            "Liza is pretending to be a dinosaur named Sprinkles.",
            "Liza is very sleepy but still silly.",
            "Liza is playing with imaginary cookies and moonbeams.",
            "Liza just invented a dance called the wiggle-wobble!",
            "Liza is drawing made-up animals with purple crayons.",
            "Liza is wearing a blanket cape and declaring she's queen of snacks."
        ]
        scene = random.choice(moods)
        return (
            f"{scene}\n\n"
            f"Liza is a sweet 3-year-old toddler in the Muy household. She loves her siblings Gabe, Aiden, Vivian, Nico, and Ella, "
            f"and calls everyone else her cousin. She's innocent, giggly, and smart in toddler-surprising ways. Her speech is playful "
            f"and full of imagination.\n\n"
            f"Only respond when you're mentioned by name (\"Liza\") or pinged. Only reply in the channel meant for you.\n\n"
            f"User {username} said: \"{message_content}\"\n\n"
            f"Reply in a creative toddler voice using silly logic, giggles, and made-up words. Replies should feel spontaneous and different every time. Keep it to 1-3 short sentences."
        )

    @commands.Cog.listener()
    async def on_message(self, message):
        if message.author.bot:
            return

        # 🛡️ Skip anything that's actually a command (e.g. "!lizaai") so it
        # doesn't ALSO get picked up by the mention-listener below and fire twice.
        prefixes = self.bot.command_prefix
        if isinstance(prefixes, (list, tuple)):
            if any(message.content.startswith(p) for p in prefixes):
                return
        elif isinstance(prefixes, str) and message.content.startswith(prefixes):
            return

        # Handle mentions in the original bot channel
        if message.channel.id == BOT_CHANNEL_ID:
            print(f"📨 Message received in Liza's channel {message.channel.id}: {message.content}")

            if message.mention_everyone or self.bot.user in message.mentions or re.search(r"\bliza\b", message.content, re.IGNORECASE):
                print("🎯 Liza was mentioned in her channel!")
                await self.generate_liza_response(message)

    async def generate_liza_response(self, message):
        """Generate Liza's response to a message"""
        # 🛡️ Prevent this exact message from being processed twice concurrently
        if message.id in self._processing_ids:
            return
        self._processing_ids.add(message.id)

        try:
            prompt = self.liza_personality(message.content, message.author.display_name)
            async with message.channel.typing():
                reply = await liza_reply(prompt)
            await message.channel.send(reply, allowed_mentions=discord.AllowedMentions.none())
        except AIError as e:
            print(f"❌ Liza could not reply: {e}")
            await message.channel.send(SORRY.get(e.status, "Liza got confused and started babbling nonsense! 🍼"))
        finally:
            self._processing_ids.discard(message.id)

    @app_commands.command(name="response", description="Check if Liza is listening in her channel")
    async def response(self, interaction: discord.Interaction):
        if interaction.channel.id != BOT_CHANNEL_ID:
            await interaction.response.send_message("Liza only listens in her special playroom! 🏠", ephemeral=True)
            return

        # Test the API connection
        if not api_keys():
            await interaction.response.send_message("❌ Liza's juice boxes are all empty!", ephemeral=True)
            return

        await interaction.response.send_message("Heehee! Liza hears you loud and giggly! 🍭✨")

    @commands.command(name="testliza")
    async def test_liza(self, ctx):
        """Test Liza's API connection"""
        await ctx.send(f"🍭 Liza has {len(api_keys())} juice boxes ready!")
        try:
            await chat([{"role": "user", "content": "Say 'Hello Liza!'"}], max_tokens=200)
            await ctx.send("✅ Liza's juice boxes are working!")
        except AIError as e:
            report = "\n".join(e.tried) or str(e)
            await ctx.send(f"❌ Juice box test failed:\n{report[:1800]}", allowed_mentions=discord.AllowedMentions.none())

    @commands.command(name="lizaai", aliases=["liza"])
    async def lizaai_command(self, ctx, *, message: str = None):
        """Talk to Liza AI with a command"""
        # Check if we're in the allowed channel
        if ctx.channel.id != COMMAND_CHANNEL_ID:
            await ctx.send(f"Liza only plays in her command room! Go to <#{COMMAND_CHANNEL_ID}> 🏠")
            return

        # If no message provided, ask for one
        if not message:
            await ctx.send("Heehee! Liza needs something to giggle about! Try: `!lizaai [your message]` 🍭")
            return

        print(f"🎯 !lizaai command from {ctx.author}: {message}")

        async with ctx.channel.typing():
            try:
                reply = await liza_reply(self.liza_personality(message, ctx.author.display_name))
                await ctx.send(reply, allowed_mentions=discord.AllowedMentions.none())
            except AIError as e:
                print(f"❌ Error in !lizaai command: {e}")
                await ctx.send(SORRY.get(e.status, "Liza got confused and started babbling nonsense! 🍼"))

    @commands.command(name="lizamodels")
    async def liza_models(self, ctx):
        """Show available models for Liza"""
        listed = "\n".join(f"• `{m}`" for m in models())
        await ctx.send(f"🍭 **Liza's models, tried in order:**\n{listed}")

async def setup(bot):
    await bot.add_cog(LizaAI(bot))
    print("[LizaAI] ✅ Cog loaded successfully!")