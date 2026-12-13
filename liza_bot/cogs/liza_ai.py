import discord
from discord.ext import commands
from discord import app_commands
import asyncio, re, random, requests, os, json
from dotenv import load_dotenv
import logging

load_dotenv()
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Load API keys
OPENROUTER_API_KEYS = [
    os.getenv("OPENROUTER_API_KEY_1"),
    os.getenv("OPENROUTER_API_KEY_2"),
    os.getenv("OPENROUTER_API_KEY_3"),
    os.getenv("OPENROUTER_API_KEY_4"),
    os.getenv("OPENROUTER_API_KEY_5"),
    os.getenv("OPENROUTER_API_KEY_6"),
]

BOT_CHANNEL_ID = 1271294510164607008  # Original Liza channel
COMMAND_CHANNEL_ID = 1451423055426355220  # New channel for !lizaai command
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
# Default to a reliable model that works on OpenRouter
MODEL = os.getenv("MODEL", "meta-llama/llama-3.3-70b-instruct:free")

# List of reliable free models on OpenRouter
RELIABLE_MODELS = [
    "meta-llama/llama-3.3-70b-instruct:free",
    "google/gemma-2-9b-it:free",
    "microsoft/phi-3.5-mini-instruct:free",
    "qwen/qwen-2.5-32b-instruct:free",
    "mistralai/mistral-7b-instruct:free"
]

class LizaAI(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self._processing_ids = set()  # 🛡️ prevents double-processing the same message
        print("[LizaAI] Cog initialized!")
        print(f"[LizaAI] Listening in channels: {BOT_CHANNEL_ID} (mentions) and {COMMAND_CHANNEL_ID} (!lizaai)")
        print(f"[LizaAI] Using model: {MODEL}")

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
            f"Reply in a creative toddler voice using silly logic, giggles, and made-up words. Replies should feel spontaneous and different every time."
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
            # Select a random API key
            api_keys = [key for key in OPENROUTER_API_KEYS if key]
            if not api_keys:
                print("❌ No API keys found!")
                await message.channel.send("Liza's juice box is empty! No API keys found. 😢")
                return

            api_key = random.choice(api_keys)

            prompt = self.liza_personality(message.content, message.author.display_name)
            print(f"📝 Prompt length: {len(prompt)} chars")

            headers = {
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
                "HTTP-Referer": "https://discord.com",
                "X-Title": "Liza Toddler Bot"
            }

            # Try the configured model first, then fall back to reliable models
            models_to_try = [MODEL] + RELIABLE_MODELS

            for model_to_try in models_to_try:
                try:
                    print(f"🤖 Trying model: {model_to_try}")

                    payload = {
                        "model": model_to_try,
                        "messages": [{"role": "user", "content": prompt}],
                        "temperature": 1.3,
                        "top_p": 0.9,
                        "max_tokens": 140
                    }

                    print(f"🚀 Sending request to OpenRouter with model: {model_to_try}")

                    response = await asyncio.to_thread(requests.post, OPENROUTER_URL, headers=headers, json=payload, timeout=30)
                    print(f"📡 Response status: {response.status_code}")

                    if response.status_code in (404, 429) or response.status_code >= 500:
                        print(f"❌ Model {model_to_try} unavailable ({response.status_code}), trying next...")
                        continue

                    response.raise_for_status()

                    data = response.json()

                    if "choices" in data and len(data["choices"]) > 0:
                        liza_reply = (data["choices"][0]["message"]["content"] or "").strip()[:2000]
                        if not liza_reply:
                            continue
                        print(f"💬 Liza's reply: {liza_reply}")
                        await message.channel.send(liza_reply, allowed_mentions=discord.AllowedMentions.none())
                        return  # Success, exit the loop
                    else:
                        print(f"❌ No choices in response: {data}")
                        break  # Exit loop if no choices

                except requests.exceptions.HTTPError as e:
                    if e.response is not None and e.response.status_code == 404:
                        print(f"❌ Model {model_to_try} not found (404)")
                        continue  # Try next model
                    else:
                        raise  # Re-raise other HTTP errors
                except (json.JSONDecodeError, KeyError, IndexError) as e:
                    print(f"❌ Malformed response from {model_to_try}: {e}")
                    continue  # Try next model instead of crashing

            # If we get here, all models failed or no choices
            await message.channel.send("Liza got confused and started babbling nonsense! 🍼")

        except requests.exceptions.Timeout:
            print("⏰ Request timed out!")
            await message.channel.send("Liza got distracted by a butterfly and forgot what she was saying! 🦋")
        except requests.exceptions.HTTPError as e:
            print(f"❌ HTTP Error: {e}")
            if hasattr(e, 'response') and e.response is not None:
                error_text = e.response.text[:100] if e.response.text else "No error text"
                print(f"❌ Error details: {error_text}")

                if e.response.status_code == 401:
                    await message.channel.send("Liza's juice box key doesn't work! (Invalid API key) 🔑")
                elif e.response.status_code == 429:
                    await message.channel.send("Liza drank too much juice too fast! (Rate limited) 🚰")
                elif e.response.status_code == 400:
                    await message.channel.send("Liza mixed up her words! (Bad request) 🤪")
                elif e.response.status_code == 404:
                    await message.channel.send("Liza can't find her favorite toy! (Model not found) 🧸")
                else:
                    await message.channel.send(f"Liza spilled her juice! (Error {e.response.status_code}) 😢")
            else:
                await message.channel.send("Liza spilled her juice and can't talk 😢")
        except Exception as e:
            print(f"❌ Unexpected error: {type(e).__name__}: {e}")
            import traceback
            traceback.print_exc()
            await message.channel.send("Liza got tangled in her blanket and needs help! 🐻")
        finally:
            self._processing_ids.discard(message.id)

    @app_commands.command(name="response", description="Check if Liza is listening in her channel")
    async def response(self, interaction: discord.Interaction):
        if interaction.channel.id != BOT_CHANNEL_ID:
            await interaction.response.send_message("Liza only listens in her special playroom! 🏠", ephemeral=True)
            return

        # Test the API connection
        api_keys = [key for key in OPENROUTER_API_KEYS if key]
        if not api_keys:
            await interaction.response.send_message("❌ Liza's juice boxes are all empty!", ephemeral=True)
            return

        await interaction.response.send_message("Heehee! Liza hears you loud and giggly! 🍭✨")

    @commands.command(name="testliza")
    async def test_liza(self, ctx):
        """Test Liza's API connection"""
        api_keys = [key for key in OPENROUTER_API_KEYS if key]
        await ctx.send(f"🍭 Liza has {len(api_keys)} juice boxes ready!")

        # Test the simplest possible request
        if api_keys:
            try:
                test_key = api_keys[0]
                headers = {
                    "Authorization": f"Bearer {test_key}",
                    "Content-Type": "application/json",
                    "HTTP-Referer": "https://discord.com",
                    "X-Title": "Liza Toddler Bot"
                }

                # Test with a reliable model
                test_payload = {
                    "model": "meta-llama/llama-3.3-70b-instruct:free",
                    "messages": [{"role": "user", "content": "Say 'Hello Liza!'"}],
                    "max_tokens": 10
                }

                test_response = await asyncio.to_thread(requests.post, OPENROUTER_URL, headers=headers, json=test_payload, timeout=10)
                if test_response.status_code == 200:
                    await ctx.send("✅ Liza's juice boxes are working!")
                else:
                    await ctx.send(f"❌ Juice box test failed: {test_response.status_code}")
            except Exception as e:
                await ctx.send(f"❌ Juice box test error: {e}")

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

        # Show typing indicator
        async with ctx.channel.typing():
            # Select a random API key
            api_keys = [key for key in OPENROUTER_API_KEYS if key]
            if not api_keys:
                await ctx.send("Liza's juice box is empty! No API keys found. 😢")
                return

            api_key = random.choice(api_keys)

            try:
                # Create a prompt for the command channel
                prompt = self.liza_personality(message, ctx.author.display_name)

                headers = {
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                    "HTTP-Referer": "https://discord.com",
                    "X-Title": "Liza Toddler Bot"
                }

                # Try models in order
                models_to_try = [MODEL] + RELIABLE_MODELS

                for model_to_try in models_to_try:
                    try:
                        payload = {
                            "model": model_to_try,
                            "messages": [{"role": "user", "content": prompt}],
                            "temperature": 1.3,
                            "top_p": 0.9,
                            "max_tokens": 140
                        }

                        response = await asyncio.to_thread(requests.post, OPENROUTER_URL, headers=headers, json=payload, timeout=30)

                        if response.status_code in (404, 429) or response.status_code >= 500:
                            continue  # Try next model

                        response.raise_for_status()

                        data = response.json()

                        if "choices" in data and len(data["choices"]) > 0:
                            liza_reply = (data["choices"][0]["message"]["content"] or "").strip()[:2000]
                            if not liza_reply:
                                continue
                            await ctx.send(liza_reply, allowed_mentions=discord.AllowedMentions.none())
                            return

                    except requests.exceptions.HTTPError as e:
                        if e.response is not None and e.response.status_code == 404:
                            continue  # Try next model
                        else:
                            raise  # Re-raise other errors
                    except (json.JSONDecodeError, KeyError, IndexError) as e:
                        print(f"❌ Malformed response from {model_to_try}: {e}")
                        continue  # Try next model instead of crashing

                # If we get here, all models failed
                await ctx.send("Liza got confused and started babbling nonsense! 🍼")

            except requests.exceptions.Timeout:
                await ctx.send("Liza got distracted by a butterfly and forgot what she was saying! 🦋")
            except requests.exceptions.HTTPError as e:
                if hasattr(e, 'response') and e.response is not None:
                    if e.response.status_code == 401:
                        await ctx.send("Liza's juice box key doesn't work! (Invalid API key) 🔑")
                    elif e.response.status_code == 429:
                        await ctx.send("Liza drank too much juice too fast! (Rate limited) 🚰")
                    elif e.response.status_code == 404:
                        await ctx.send("Liza can't find her favorite toy! (Model not found) 🧸")
                    else:
                        await ctx.send("Liza spilled her juice! 😢")
                else:
                    await ctx.send("Liza spilled her juice and can't talk 😢")
            except Exception as e:
                print(f"❌ Error in !lizaai command: {e}")
                await ctx.send("Liza got tangled in her blanket and needs help! 🐻")

    @commands.command(name="lizamodels")
    async def liza_models(self, ctx):
        """Show available models for Liza"""
        await ctx.send(
            "🍭 **Liza's Available Models:**\n"
            f"• Current: `{MODEL}`\n"
            "• Reliable backups:\n"
            "  - `meta-llama/llama-3.3-70b-instruct:free`\n"
            "  - `google/gemma-2-9b-it:free`\n"
            "  - `microsoft/phi-3.5-mini-instruct:free`\n"
            "  - `qwen/qwen-2.5-32b-instruct:free`\n"
            "  - `mistralai/mistral-7b-instruct:free`"
        )

async def setup(bot):
    await bot.add_cog(LizaAI(bot))
    print("[LizaAI] ✅ Cog loaded successfully!")