"""The characters. Edit this file to change names, emojis, traits or clues."""

# name, server emoji name, traits, age, family, place in family
CHARACTERS = [
    ("Shaun", "hawhar", "nimble, loyal, empathetic", 16, "Sadsarin", "Addison's younger brother"),
    ("Addison", "feeling_silly", "kind, considerate, optimistic", 18, "Sadsarin", "Shaun's older sister"),
    ("Dylan", "approved", "confident, decisive, impulsive", 22, "Pastorin", "oldest of the whole group"),
    ("Jill", "que", "unbiased, observant, curious", 17, "Nainggolan", "Kate's older sister"),
    ("Kate", "LOL", "witty, outspoken, self-starter", 15, "Nainggolan", "Jill's younger sister"),
    ("Gabe", "zesty", "determined, dependable", 17, "Muy", "oldest brother"),
    ("Aiden", "aidun", "compassionate, creative, fair", 15, "Muy", "middle brother"),
    ("Vivian", "leshame", "sensible, caring, cool-headed", 19, "Muy", "oldest sister"),
    ("Ella", "ellasigma", "soft-spoken, intelligent, light-hearted", 12, "Muy", "youngest sister, youngest of the group"),
    ("Nico", "sips_milk", "wildcard, humorous, well-spirited", 13, "Muy", "youngest brother"),
]

FEMALE = {"Addison", "Jill", "Kate", "Vivian", "Ella"}     # everyone else is male


def pronouns(name):
    """{"he": "she", "him": "her", "his": "her"} for a girl, the male forms otherwise."""
    he, him, his = ("she", "her", "her") if name in FEMALE else ("he", "him", "his")
    return {"he": he, "him": him, "his": his}


NAMES = [c[0] for c in CHARACTERS]
EMOJI = {c[0]: c[1] for c in CHARACTERS}

# The deduction puzzle. Each game picks FEATURES_PER_GAME of these categories (never one used in the
# game just before). Every character gets one option from each, no two the same full set. After each
# murder, one clue reveals one of the murderer's options. To add a category, copy a block.
FEATURES_PER_GAME = 4

FEATURES = {
    "top": {
        "options": [("🟥", "red hoodie"), ("🟦", "blue hoodie")],
        "clues": ["A thread from a **{}** was snagged at the scene.",
                  "Someone saw a **{}** slip around the corner."],
    },
    "socks": {
        "options": [("🟩", "green socks"), ("🟪", "purple socks")],
        "clues": ["Fuzz from **{}** was stuck to the floor.",
                  "A flash of **{}** showed under the table."],
    },
    "hat": {
        "options": [("🧢", "baseball cap"), ("🧶", "knit beanie")],
        "clues": ["The shadow on the wall was wearing a **{}**.",
                  "Someone left a dent in the dust shaped like a **{}**."],
    },
    "shoes": {
        "options": [("👟", "sneakers"), ("🩴", "slippers")],
        "clues": ["Fresh prints from **{}** led away from the spot.",
                  "Someone heard **{}** hurrying down the hall."],
    },
    "snack": {
        "options": [("🍿", "popcorn"), ("🥭", "dried mango")],
        "clues": ["Crumbs of **{}** were scattered nearby.",
                  "The air nearby still smelled like **{}**."],
    },
    "drink": {
        "options": [("🧋", "boba"), ("☕", "hot cocoa")],
        "clues": ["A splash of **{}** was found on the floor.",
                  "A ring from a cup of **{}** was left behind."],
    },
    "sweet": {
        "options": [("🍫", "chocolate"), ("🍬", "gummy candy")],
        "clues": ["A wrapper from some **{}** was left behind.",
                  "There was a sticky smudge of **{}** on the door."],
    },
    "light": {
        "options": [("🔦", "flashlight"), ("🕯️", "candle")],
        "clues": ["A witness saw the glow of a **{}**.",
                  "Someone dropped something: it came from a **{}**."],
    },
    "rain": {
        "options": [("☂️", "umbrella"), ("🧥", "raincoat")],
        "clues": ["Water dripping from a **{}** made a trail.",
                  "A witness glimpsed a shadow with a **{}**."],
    },
    "tech": {
        "options": [("🎧", "headphones"), ("📷", "camera")],
        "clues": ["A witness says the shadow had their **{}** with them.",
                  "A strap or cord from someone's **{}** was caught on a chair."],
    },
    "game": {
        "options": [("🃏", "playing cards"), ("🎲", "lucky dice")],
        "clues": ["One piece of someone's **{}** was lying at the scene.",
                  "Someone heard the rattle and shuffle of **{}**."],
    },
    "hobby": {
        "options": [("🎨", "paint set"), ("🎸", "ukulele")],
        "clues": ["A witness says the shadow had their **{}** with them.",
                  "A little something from a **{}** turned up on the floor."],
    },
    "comfort": {
        "options": [("🧸", "teddy bear"), ("🛌", "pillow")],
        "clues": ["A tuft of stuffing from someone's **{}** was found.",
                  "A witness saw the shadow hugging a **{}**."],
    },
    "paper": {
        "options": [("📚", "comic book"), ("📝", "notebook")],
        "clues": ["A torn page from a **{}** was on the floor.",
                  "A witness saw a **{}** tucked under the shadow's arm."],
    },
    "wear": {
        "options": [("👓", "glasses"), ("⌚", "watch")],
        "clues": ["A witness saw a glint from the shadow's **{}**.",
                  "A tiny scratch at the scene looked like it came from someone's **{}**."],
    },
}
