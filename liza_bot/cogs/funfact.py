from discord.ext import commands
import aiohttp
import asyncio

class FunFactCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.command(name="funfact")
    async def funfact(self, ctx):
        fact = "Oops! The fun fact machine is taking a nap."
        try:
            timeout = aiohttp.ClientTimeout(total=10)
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.get("https://uselessfacts.jsph.pl/api/v2/facts/random?language=en") as response:
                    if response.status == 200:
                        fact = (await response.json()).get("text", fact)
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError):
            pass

        await ctx.send(f"🧠 Fun Fact: {fact}")

async def setup(bot):
    await bot.add_cog(FunFactCog(bot))