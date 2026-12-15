"""Each character's "tell": a quiet habit they only have while they are the murderer.

The game decides who accuses whom and who gets attacked, so these habits really happen.
The AI only writes the words, and is never told who the murderer is.
"""
from .cast import FEMALE

TELLS = {
    "Shaun": "Only ever accuses the medic or the detective. Once both are gone, accuses nobody.",
    "Addison": "Never attacks the medic.",
    "Dylan": "If accused, goes after the accusers first, in the order they accused. No tell if nobody does.",
    "Jill": "Never the first to accuse someone. Only piles on after somebody else has.",
    "Kate": "Never attacks Jill. If Jill is voted out, the medic can no longer stop Kate.",
    "Gabe": "Accuses at least one new person every round.",
    "Aiden": "Goes after people nobody has accused yet.",
    "Vivian": "Once the detective is gone, every new clue is false.",
    "Ella": "Never speaks up in a discussion unless someone has just spoken to her.",
    "Nico": "First kill is always a girl. After that, goes after a girl 2 times in 3 while any are left.",
}
NICO_GIRL_CHANCE = 2 / 3


def accused_order(game, name):
    """Everyone who has accused this character, earliest first."""
    return list(dict.fromkeys(a for a, t in game.accusations if t == name))


def choose_victim(game, shield):
    """Who the murderer goes after tonight. shield is the medic's pick, or None."""
    m, rng = game.murderer, game.rng
    targets = [n for n in game.alive if n != m]

    def narrow(keep):
        """Apply a preference, unless it would leave nobody to choose."""
        kept = [n for n in targets if keep(n)]
        return kept or targets

    if m == "Addison":
        targets = narrow(lambda n: n != game.medic)
    elif m == "Kate":
        targets = narrow(lambda n: n != "Jill")
        if game.dead.get("Jill", "").startswith("wrongly voted out"):
            targets = narrow(lambda n: n != shield)
    elif m == "Dylan":
        for accuser in accused_order(game, "Dylan"):
            if accuser in targets:
                return accuser
    elif m == "Aiden":
        accused = {t for _, t in game.accusations}
        targets = narrow(lambda n: n not in accused)
    elif m == "Nico":
        girls = [n for n in targets if n in FEMALE]
        if girls:
            first = not any(how.startswith("murdered") for how in game.dead.values())
            if first or rng.random() < NICO_GIRL_CHANCE:
                return rng.choice(girls)
            targets = narrow(lambda n: n not in FEMALE)
    return rng.choice(targets)


def plan_accusations(game):
    """Who accuses whom in the next conversation, as [(accuser, accused)] in speaking order."""
    m, rng, alive = game.murderer, game.rng, game.alive
    innocents = [n for n in alive if n != m]
    plan = []
    for accuser in rng.sample(innocents, min(len(innocents), 3 if len(alive) > 6 else 2)):
        others = [n for n in alive if n != accuser]
        if rng.random() < 0.5:                       # half the time they follow the clues
            best = max(game.hits(n) for n in others)
            others = [n for n in others if game.hits(n) == best]
        plan.append((accuser, rng.choice(others)))

    others = [n for n in alive if n != m]
    wants = rng.random() < 0.6                       # the murderer joins in about as often as anyone
    place = rng.randint(0, len(plan))
    if m == "Shaun":
        others = [n for n in (game.medic, game.detective) if n in others]
    elif m == "Gabe":
        before = {t for a, t in game.accusations if a == "Gabe"}
        others = [n for n in others if n not in before] or others
        wants = True
    elif m == "Jill":
        already = {t for _, t in game.accusations} | {t for _, t in plan}
        others = [n for n in others if n in already]
    elif m == "Ella":
        others = [a for a, t in plan if t == "Ella"]  # she only answers someone who came at her
    if wants and others:
        target = rng.choice(others)
        if m == "Jill" and target not in {t for _, t in game.accusations}:
            place = 1 + next(i for i, (_, t) in enumerate(plan) if t == target)
        if m == "Ella":
            place = 1 + next(i for i, (a, t) in enumerate(plan) if t == "Ella" and a == target)
        plan.insert(place, (m, target))
    return plan


def quiet_unless_spoken_to(lines, name):
    """Drop a character's lines unless the line just before them was someone else saying their name."""
    kept = []
    for speaker, text in lines:
        if speaker != name or (kept and kept[-1][0] != name and name in kept[-1][1]):
            kept.append((speaker, text))
    return kept
