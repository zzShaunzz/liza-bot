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

NAMES = [c[0] for c in CHARACTERS]
EMOJI = {c[0]: c[1] for c in CHARACTERS}

# The deduction puzzle. Every game, each character is given one option from each
# pair (no two characters get the same full set). After each murder, one clue
# reveals one of the murderer's options, so players can narrow down the suspects.
FEATURES = {
    "top": {
        "options": [("🟥", "red hoodie"), ("🟦", "blue hoodie")],
        "clue": "A thread from a **{}** was snagged at the scene.",
    },
    "snack": {
        "options": [("🍿", "popcorn"), ("🥭", "dried mango")],
        "clue": "Crumbs of **{}** were scattered nearby.",
    },
    "shoes": {
        "options": [("👟", "sneakers"), ("🩴", "slippers")],
        "clue": "Fresh prints from **{}** led away from the spot.",
    },
    "item": {
        "options": [("🔦", "flashlight"), ("☂️", "umbrella")],
        "clue": "A witness glimpsed a shadow holding a **{}**.",
    },
}
