"""/commands: one list of everything Liza can do.

The list is built from whatever is actually loaded, so new commands show up on their own.
Add a line to NOTES to give a command a friendlier description.
"""
import discord
from discord import app_commands
from discord.ext import commands

NOTES = {
    "auditverify": "Re-check who should have the verified role (mods)",
    "cleardupe": "Remove duplicate media reposts (needs Manage Messages)",
    "closestbday": "Show the next upcoming birthday",
    "debug": "Show the bot's status",
    "funfact": "Get a random fun fact",
    "help": "Discord's built-in command help",
    "lastbday": "Show the most recent birthday",
    "lizaai": "Talk to Liza (also !liza)",
    "lizamodels": "See which AI models Liza uses",
    "lizasay": "Make Liza say something (owner only)",
    "mediapull": "Pull an old photo or video",
    "messagepull": "Pull an old message using a menu (also !mp)",
    "mmguide": "How to play the murder mystery, including murderer tells",
    "mmrelearn": "Re-learn how everyone types for the murder mystery (mods)",
    "mmtest": "Check that AI dialogue is working (mods)",
    "mmunlock": "Unlock the murder mystery channel if it's stuck (mods)",
    "randompull": "Pull a random message",
    "syncslash": "Re-send slash commands to Discord (mods)",
    "testliza": "Check Liza's AI connection",
    "textpull": "Pull an old text message",
    "version": "Show the bot's version",
}
SLASH_NOTES = {
    "version": "Show the zombie game's version",
    "messagepull": "Pull an old message using a menu",
}


def describe(name, fallback, notes):
    text = notes.get(name) or (fallback or "").strip().split("\n")[0]
    return text or "No description yet"


def pages(lines, size=3900):
    """Split lines into chunks that fit in an embed."""
    out = [""]
    for line in lines:
        if len(out[-1]) + len(line) + 1 > size:
            out.append("")
        out[-1] += line + "\n"
    return out


class CommandList(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    def lines(self):
        slash = sorted(self.bot.tree.get_commands(), key=lambda c: c.name)
        prefix = sorted((c for c in self.bot.commands if not c.hidden), key=lambda c: c.name)
        out = ["**Slash commands**"]
        out += [f"`/{c.name}` {describe(c.name, getattr(c, 'description', ''), SLASH_NOTES)}" for c in slash]
        out += ["", "**Exclamation commands**"]
        out += [f"`!{c.name}` {describe(c.name, c.help, NOTES)}" for c in prefix]
        return out

    @app_commands.command(name="commands", description="See every command Liza has")
    async def list_commands(self, interaction: discord.Interaction):
        first, *rest = [discord.Embed(description=text) for text in pages(self.lines())]
        first.title = "🍭 Liza's commands"
        await interaction.response.send_message(embed=first, ephemeral=True)
        for embed in rest:
            await interaction.followup.send(embed=embed, ephemeral=True)


async def setup(bot):
    await bot.add_cog(CommandList(bot))
