"""The private "Review tells" menu that players can open before each vote."""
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


class TellBrowser(discord.ui.View):
    """Pick a character to read their tell, or read all ten. Only the person who opened it sees it."""

    def __init__(self, alive, emojis=None):
        super().__init__(timeout=300)
        self.alive = set(alive)
        self.emojis = emojis or {}
        suspects_first = sorted(NAMES, key=lambda n: n not in self.alive)     # keeps cast order within each group
        self.menu = discord.ui.Select(
            placeholder="Pick a character...",
            options=[discord.SelectOption(label="All ten", value="all", emoji="📋")] + [
                discord.SelectOption(label=name, value=name, description=self.status(name),
                                     emoji=self.emojis.get(name) or ("🔎" if name in self.alive else "💀"))
                for name in suspects_first
            ],
        )
        self.menu.callback = self.choose
        self.add_item(self.menu)

    def status(self, name):
        return "Still a suspect" if name in self.alive else "Out of the game"

    def text(self, choice):
        if choice == "all":
            rows = "\n".join(f"{named(n, self.emojis)}{'' if n in self.alive else ' 💀'}: {TELLS[n]}" for n in NAMES)
            return f"### 🎭 Murderer tells\n{rows}"
        return f"### {named(choice, self.emojis)}\n-# {self.status(choice)}\nAs the murderer: {TELLS[choice]}"

    async def choose(self, interaction):
        await interaction.response.edit_message(content=self.text(self.menu.values[0]), view=self)


def tells_button(alive, emojis=None):
    """A button for the discussion and vote messages. alive is a list of who's still in."""
    button = discord.ui.Button(label="Review tells", emoji="🎭", style=discord.ButtonStyle.primary)

    async def pressed(interaction):
        view = TellBrowser(alive, emojis or server_emojis(interaction.guild))
        await interaction.response.send_message(
            "🎭 Each cousin has a habit they only show as the murderer. Pick one to review.",
            view=view, ephemeral=True)

    button.callback = pressed
    return button
