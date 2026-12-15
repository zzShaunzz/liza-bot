"""The private "Review tells" menu that players can open before each vote."""
import discord

from .cast import NAMES
from .tells import TELLS


class TellBrowser(discord.ui.View):
    """Pick a character to read their tell, or read all ten. Only the person who opened it sees it."""

    def __init__(self, alive):
        super().__init__(timeout=300)
        self.alive = set(alive)
        suspects_first = sorted(NAMES, key=lambda n: n not in self.alive)     # keeps cast order within each group
        self.menu = discord.ui.Select(
            placeholder="Pick a character...",
            options=[discord.SelectOption(label="All ten", value="all", emoji="📋")] + [
                discord.SelectOption(label=name, value=name, description=self.status(name),
                                     emoji="🔎" if name in self.alive else "💀")
                for name in suspects_first
            ],
        )
        self.menu.callback = self.choose
        self.add_item(self.menu)

    def status(self, name):
        return "Still a suspect" if name in self.alive else "Out of the game"

    def text(self, choice):
        if choice == "all":
            rows = "\n".join(f"{'🔎' if n in self.alive else '💀'} **{n}:** {TELLS[n]}" for n in NAMES)
            return f"### 🎭 Murderer tells\n{rows}"
        return f"### 🎭 {choice}\n-# {self.status(choice)}\nAs the murderer: {TELLS[choice]}"

    async def choose(self, interaction):
        await interaction.response.edit_message(content=self.text(self.menu.values[0]), view=self)


def tells_button(alive):
    """A button for the discussion and vote messages. alive is a function or list of who's still in."""
    button = discord.ui.Button(label="Review tells", emoji="🎭", style=discord.ButtonStyle.primary)

    async def pressed(interaction):
        view = TellBrowser(alive() if callable(alive) else alive)
        await interaction.response.send_message(
            "🎭 Each cousin has a habit they only show as the murderer. Pick one to review.",
            view=view, ephemeral=True)

    button.callback = pressed
    return button
