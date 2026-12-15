"""Story text for the zombie game when the AI can't be reached, so a game is never cut off."""
import random

SETTINGS = [
    "A flooded shopping mall where the emergency lights still flicker above the drowned escalators.",
    "A mountain ski lodge buried in snow, with something scratching at the cellar door.",
    "A dark amusement park where the carousel still turns on a dying generator.",
    "A locked-down aquarium where cracked tanks drip into the silent halls.",
]
SCENES = [
    "{a} barricades the nearest door while {b} searches for supplies.",
    "A groan echoes from outside, and {a} signals everyone to stay low.",
    "{a} finds a flickering radio, but {b} says the noise could draw them closer.",
    "{a} shares the last of the water with {b}.",
    "The floorboards creak, and {a} stands guard by the window.",
    "{a} argues with {b} about which way is safest.",
    "{a} patches up a torn backpack while {b} keeps watch.",
    "Shapes move in the fog, and {a} helps {b} drag a table across the entrance.",
]
DILEMMAS = [
    ("The barricade is splintering and the noise outside is getting louder.",
     "There is only one way out, and nobody knows what is waiting there.",
     "Hold the barricade and buy some time.", "Slip out the back before it breaks."),
    ("The last of the food is gone and everyone is weakening.",
     "A store across the road might still have supplies.",
     "Send a small party across the road.", "Stay together and ration what is left."),
    ("A voice on the radio promises a safe shelter nearby.",
     "It could be a rescue or it could be a trap.",
     "Follow the voice to the shelter.", "Ignore it and fortify this place."),
    ("The generator is failing and the lights will die soon.",
     "The spare fuel is in a dark room that has gone very quiet.",
     "Go after the fuel now.", "Wait out the night in the dark."),
]
OUTCOMES = [
    "The plan starts well, then a horde pours around the corner.",
    "Everyone moves fast, but the noise wakes something much too close.",
    "It works for a moment before the floor gives way and scatters the group.",
]


def text(kind, game):
    """Backup text for one step of a round, in the format that step expects."""
    if kind == "setting" or game is None:
        return random.choice(SETTINGS)
    alive = [name.split()[0] for name in game.alive] or ["Someone"]
    pair = lambda: random.sample(alive, 2) if len(alive) > 1 else (alive[0], alive[0])
    if kind == "scene":
        rows = []
        for line in random.sample(SCENES, 4):
            a, b = pair()
            rows.append("• " + line.format(a=a, b=b))
        return "\n".join(rows)
    if kind == "summary":
        return "The survivors dig in as the dead close around them"
    if kind == "health":
        return "\n".join(f"• {n}: {random.choice(['Alert, tense', 'Tired, hungry', 'Shaken, steady'])}"
                         for n in alive)
    if kind == "dynamics":
        a, b = pair()
        return f"• {a} and {b} lean on each other to stay calm.\n• Tempers are short and nobody agrees on the plan."
    if kind in ("dilemma", "choices"):
        picked = random.choice(DILEMMAS)
        game.backup_dilemma = picked
        if kind == "dilemma":
            return f"• {picked[0]}\n• {picked[1]}"
        return f"1. {picked[2]}\n2. {picked[3]}"
    if kind == "outcome":
        return f"• {random.choice(OUTCOMES)}"
    if kind == "deaths":
        return "DIED: None"                 # the game then picks who falls this round
    dead = ", ".join(name.split()[0] for name in game.dead) or "nobody"
    return (f"• The outbreak trapped the group and forced one hard choice after another.\n"
            f"• They lost {dead} along the way.\n"
            f"• {'Only ' + ', '.join(alive) + ' made it through' if game.alive else 'Nobody made it out'}.")
