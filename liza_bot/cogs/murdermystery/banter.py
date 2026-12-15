"""Backup dialogue, used when the AI is unavailable.

Each scene is one short exchange where every line answers the one before it.
In scenes, a, b, c and d stand for four different cousins, and {a} is a's name.
A scene written with real names only plays when all of those cousins are still in the game.
{v_he}, {v_him} and {v_his} become the right words for the person who just left (he or she, and so on).
To add your own, copy a scene and change the lines.
"""

# ---- Before the first murder: no deaths, no suspects ------------------------
BANTER = [
    [("a", "{b}, did you actually pack anything useful?"),
     ("b", "I packed a speaker, {a}. That's survival gear."),
     ("c", "Only if your playlist is better than last time, {b}."),
     ("b", "That was ONE song, {c}. Let it go.")],
    [("a", "Who ate the last of grandma's lumpia?"),
     ("b", "Why are you looking at me, {a}?"),
     ("a", "You have sauce on your sleeve, {b}."),
     ("c", "Case closed. You owe all of us a batch, {b}.")],
    [("a", "{b}, I claim the couch tonight."),
     ("b", "You can't claim it, {a}. I've been sitting here an hour."),
     ("c", "You two can fight. I'm taking the beanbag."),
     ("a", "The beanbag has a hole in it, {c}. Good luck.")],
    [("a", "Okay, ghost stories or cards?"),
     ("b", "Cards, {a}. Your ghost stories never end."),
     ("c", "They end, {b}. Just not anywhere good."),
     ("a", "Wow, {c}. Now you're definitely getting the long one.")],
    [("a", "{b}, can you braid my hair before the movie?"),
     ("b", "Only if you stop moving this time, {a}."),
     ("a", "I moved once, {b}!"),
     ("c", "It was more like forty times, {a}. I counted.")],
    [("a", "I made a schedule for tonight. Nobody panic."),
     ("b", "A schedule, {a}? It's a sleepover."),
     ("a", "Snacks at eight, games at nine, {b}."),
     ("c", "Put a nap at nine-fifteen for me, {a}.")],
    [("a", "{b}, why are you wearing socks with sandals?"),
     ("b", "Comfort has no rules, {a}."),
     ("c", "It has at least one, {b}, and you broke it."),
     ("b", "Stay mad, {c}. My toes are warm.")],
    [("a", "Truth or dare. {b}, go."),
     ("b", "Dare, {a}. I fear nothing."),
     ("a", "Text your mom that you love her, {b}."),
     ("c", "That's the sweetest dare I've ever heard, {a}.")],
    [("a", "Did anyone else hear that noise upstairs?"),
     ("b", "That was my stomach, {a}. Don't call anyone."),
     ("c", "Your stomach was upstairs, {b}?"),
     ("b", "It's very independent, {c}.")],
    [("a", "{b}, remember when you cried over that board game?"),
     ("b", "You flipped the board, {a}. That was grief."),
     ("c", "I still find little houses under the rug because of you, {a}.")],
    [("a", "Group photo before anyone looks tired."),
     ("b", "Too late, {a}. I was born tired."),
     ("c", "Just stand behind me then, {b}."),
     ("a", "Nobody's hiding, {c}. Everyone smile.")],
    [("a", "{b}, teach me that card trick."),
     ("b", "A magician never tells, {a}."),
     ("c", "You dropped half the deck last time, {b}."),
     ("b", "That was part of the trick, {c}. Probably.")],
    [("a", "If we lose power, I'm calling dibs on {b} as my buddy."),
     ("b", "Flattered, {a}. Also, you just want my charger."),
     ("a", "I want you AND your charger, {b}.")],
    [("a", "What's everybody's plan for winter break?"),
     ("b", "Sleep until it's spring, {a}."),
     ("c", "You said that last year and joined three things, {b}."),
     ("b", "Don't expose me, {c}.")],
    [("a", "{b}, I saved you a seat."),
     ("b", "Aw, {a}. What do you want?"),
     ("a", "Half your blanket, {b}. Obviously.")],
    [("a", "I'm making hot chocolate. Who's in?"),
     ("b", "Me, {a}. Extra marshmallows."),
     ("c", "Define extra, because last time {b} used the whole bag.")],
    [("Addison", "Shaun, did you text Mom that we got here?"),
     ("Shaun", "I did, Addison. She said to listen to you."),
     ("Addison", "See, Shaun? Even Mom knows."),
     ("Shaun", "She also said you have to share the charger.")],
    [("Kate", "Jill, I borrowed your sweater."),
     ("Jill", "Borrowed means you asked, Kate."),
     ("Kate", "I'm asking now, Jill. Very respectfully."),
     ("Jill", "You already spilled on it, didn't you?")],
    [("Gabe", "Nico, take your shoes off the table."),
     ("Nico", "They're guests too, Gabe."),
     ("Vivian", "Then your guests can wait outside, Nico."),
     ("Nico", "Two against one. This family has no loyalty.")],
    [("Ella", "Aiden, can you draw me as a queen?"),
     ("Aiden", "Of course, Ella. Crown or tiara?"),
     ("Ella", "Both, Aiden. I've had a long week."),
     ("Nico", "Draw me as her court jester while you're at it.")],
    [("Dylan", "I'm the oldest, so I pick the movie."),
     ("Vivian", "That's not a rule, Dylan."),
     ("Dylan", "It is as of right now, Vivian."),
     ("Kate", "Great, then as of right now I veto it.")],
]

AGREE = [
    "Honestly, {p}, I was about to say that.",
    "I'm staying out of this one, {p}.",
    "{p}, you're all a lot. I love it here.",
    "Keep going, {p}. I'm just here for the drama.",
]

# ---- Right after something happens. {v} is who just left the game. ----------
REACTIONS = {
    "murdered": [
        [("a", "No. {v} was just here. I was literally talking to {v_him}."),
         ("b", "I know, {a}. Come sit by me, okay?")],
        [("a", "{v}?! This isn't a joke anymore."),
         ("b", "Nobody's laughing, {a}. Everybody stay where we can see you.")],
        [("a", "I told {v} not to go off alone."),
         ("b", "It's not your fault, {a}. Someone here did this.")],
        [("a", "I think I'm going to be sick. Poor {v}."),
         ("b", "Breathe, {a}. We figure out who, for {v}.")],
        [("a", "Okay, I'm scared now. {v} is actually gone."),
         ("b", "Me too, {a}. But panicking helps the murderer.")],
        [("a", "{v} still owed me five dollars."),
         ("b", "Seriously, {a}? Now?"),
         ("a", "I cope with jokes, {b}. I'm going to miss {v_him}.")],
    ],
    "saved": [
        [("a", "{v}! You're shaking. Are you okay?"),
         ("v", "Barely, {a}. Somebody came for me, and somebody else saved me."),
         ("a", "Whoever the medic is, thank you.")],
        [("a", "Wait, {v} made it?"),
         ("v", "Don't sound so surprised, {a}."),
         ("a", "I'm relieved, {v}! Surprised and relieved.")],
        [("a", "{v}, did you see who it was?"),
         ("v", "Too dark, {a}. I just heard breathing."),
         ("b", "Then nobody goes anywhere alone.")],
        [("a", "That was way too close, {v}."),
         ("v", "I know, {a}. Stay next to me from now on.")],
    ],
    "voted_out": [
        [("a", "We sent {v} away and {v_he} was innocent."),
         ("b", "Don't remind me, {a}. I still see {v_his} face.")],
        [("a", "I was so sure about {v}."),
         ("b", "That's the problem, {a}. Someone wanted us sure.")],
        [("a", "We owe {v} the biggest apology ever."),
         ("b", "Then let's get it right this time, {a}.")],
        [("a", "So the murderer just watched us get rid of {v}."),
         ("b", "And probably voted with us, {a}. Think about that.")],
    ],
    "stalemate": [
        [("a", "So nobody can agree. Great."),
         ("b", "Then stop arguing in circles, {a}, and pick a name.")],
        [("a", "I didn't want to send the wrong person home."),
         ("b", "I get it, {a}, but waiting isn't free.")],
        [("a", "Somebody here is loving how confused we are."),
         ("b", "Then let's be less confused, {a}. Start talking.")],
        [("a", "We split the vote. The murderer must be thrilled."),
         ("b", "Which is why I'm watching faces, {a}. Including yours.")],
    ],
}

# ---- Accusations. The game decides who accuses whom; these are the words. ----
# {t} is the person being accused, {a} is the accuser. Any opener works with any reason.
OPENERS = [
    "{t}, ", "Honestly, {t}, ", "I hate to say it, {t}, but ", "Not to start anything, {t}, but ",
    "Okay, {t}, ", "Sorry, {t}, but ", "Real talk, {t}: ", "Hold on, {t}, ", "I've been thinking, {t}, and ",
]
AGREEING = ["I have to agree, {t}: ", "It's not just me, then. {t}, ", "I was wondering the same, {t}: "]
REASONS = [
    "you've been way too calm about all this.", "you vanished right before the lights went out.",
    "you keep changing your story.", "you laughed at a very strange moment.",
    "you keep glancing at the door.", "you got quiet the second we started talking.",
    "you were awfully quick to say it wasn't you.", "you offered to clean up, and you never do that.",
    "your alibi has more holes than my socks.", "you haven't looked anyone in the eye.",
    "you keep asking what everyone else saw.", "you were hanging around that hallway.",
    "you're smiling, and I don't like it.", "you know a little too much about what happened.",
    "you've been following people around all night.",
]
CLUE_REASONS = [
    "the newest clue points straight at your {clue}.", "that new clue sounds exactly like your {clue}.",
    "that clue and your {clue} match a little too well.",
]
DEFENCES = [
    "{a}, I was getting water. That's the whole story.", "Wow, {a}. I'm scared, not guilty.",
    "You're reaching, {a}.", "{a}, I would never. You know that.",
    "Check my pockets, {a}. You'll only find crumbs.", "That's a big claim with no proof, {a}.",
    "Fine, {a}, watch me all night. You'll get bored.", "{a}, I act like this every day. Ask anyone.",
    "Me? {a}, I can't even keep a birthday secret.", "I hear you, {a}, but you've got the wrong cousin.",
    "{a}, pointing at me won't keep anyone safe.", "I was nowhere near it, {a}, and I'm a little hurt.",
]
COMEBACKS = [                       # a defence that turns straight into an accusation of {t}
    "Not me, {a}. Look at {t} instead.", "You've got it backwards, {a}. I'd ask {t} a few questions.",
    "While you stare at me, {a}, {t} is getting away with something.",
]
THOUGHTS = [
    "Let's hear everyone out before we decide.", "I don't know what to believe anymore.",
    "Everybody breathe. Yelling won't help.", "One wrong vote and we lose someone innocent.",
    "Can we please stick together until we vote?", "I'm keeping my eyes on all of you.",
    "My head hurts. Is there any food left?", "Somebody here is a really good actor.",
    "Whatever we do, we do it together.", "I wish we could just rewind the whole night.",
]
