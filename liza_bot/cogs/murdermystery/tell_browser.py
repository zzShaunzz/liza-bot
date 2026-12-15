"""The private reference buttons on the discussion and vote messages."""
import discord

from .cast import EMOJI, NAMES
from .tells import TELLS


def server_emojis(guild):
    """{character: their server emoji}, for the ones the server has."""
    server = {e.name.lower(): e for e in getattr(guild, "emojis", ())}
    return {name: server[wanted.lower()] for name, wanted in EMOJI.items() if wanted.lower() in server}


def named(name, emojis):
    """"emoji **name**", or just the bold name if the server doesn't have the emoji."""
    return f"{emojis[name]} **{name}**" if name in emojis else f"**{name}**"


def tells_embed(alive, emojis):
    """All ten tells in one list. Anyone out of the game is marked."""
    rows = "\n\n".join(f"{named(n, emojis)}{'' if n in alive else ' 💀'}: {TELLS[n]}" for n in NAMES)
    return discord.Embed(
        title="🎭 Murderer tells",
        description=f"Each cousin has a habit they only show as the murderer. 💀 means out of the game.\n\n{rows}")


def tells_button(alive, emojis=None):
    """A button for the discussion and vote messages. alive is a list of who's still in."""
    button = discord.ui.Button(label="Review tells", emoji="🎭", style=discord.ButtonStyle.primary)

    async def pressed(interaction):
        embed = tells_embed(set(alive), emojis or server_emojis(interaction.guild))
        await interaction.response.send_message(embed=embed, ephemeral=True)

    button.callback = pressed
    return button


def note_button(label, emoji, text):
    """A button that privately shows a note: the detective's case file, or the likeliest suspects."""
    button = discord.ui.Button(label=label, emoji=emoji, style=discord.ButtonStyle.primary)

    async def pressed(interaction):
        await interaction.response.send_message(embed=discord.Embed(description=text), ephemeral=True)

    button.callback = pressed
    return button
