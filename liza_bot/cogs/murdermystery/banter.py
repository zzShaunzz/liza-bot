"""Backup dialogue, used when the AI is unavailable.

Each scene is one short exchange where every line answers the one before it.
In scenes, a, b, c and d stand for four different cousins, and {a} is a's name.
A scene written with real names only plays when all of those cousins are still in the game.
{v_he}, {v_him} and {v_his} become the right words for the person who just left (he or she, and so on).
To add your own, copy a scene and change the lines.
"""

# ---- Before the first murder: no deaths, no suspects ------------------------
# Each topic is a four-part exchange, and one line is picked for each part, so the same topic
# rarely plays out the same way twice. a asks b, b answers, c chimes in, a replies to c.
# Every line in one part must make sense after every line in the part before it.
PIVOTS = ["Okay, new subject. ", "Anyway. ", "Completely different thing. ", "Before I forget. "]

TOPICS = {
    "floor": [
        ["{b}, you're taking the floor tonight, right?", "{b}, we're one bed short, and I vote you.",
         "{b}, how do you feel about sleeping in the hallway?"],
        ["Absolutely not, {a}. My back has standards.", "Only if I get every pillow, {a}.",
         "I called the good spot an hour ago, {a}."],
        ["You slept on a pile of coats once, {b}.", "Take the floor, {b}. I'll throw you a blanket.",
         "You're very dramatic about carpet, {b}."],
        ["Then you can have the floor, {c}.", "Nobody asked the peanut gallery, {c}.",
         "Fine, {c}, we'll settle it with a coin."],
    ],
    "movie": [
        ["{b}, please don't pick a scary movie again.", "{b}, you're in charge of the movie. Choose wisely.",
         "{b}, what are we watching after this?"],
        ["Something with a talking dog, {a}.", "A mystery, {a}. I always guess the ending.",
         "The longest one I can find, {a}."],
        ["You fell asleep ten minutes into the last one, {b}.", "If there's singing, {b}, I'm leaving.",
         "You said that last time and we watched a documentary about cheese, {b}."],
        ["It was a very good documentary, {c}.", "Then you pick, {c}, and we'll all complain.",
         "Let {c} sit by the door, just in case."],
    ],
    "cooking": [
        ["{b}, can you help me make pancakes later?", "{b}, I'm cooking tonight. Want to be my assistant?",
         "{b}, how hard can homemade pizza be?"],
        ["The last time you cooked, {a}, the smoke alarm sang.", "Only if I get to taste everything, {a}.",
         "I'll help, {a}, but I'm not doing dishes."],
        ["Please keep {b} away from the salt.", "I'm ordering backup food, just so you know, {b}.",
         "Can I be the judge? I'm very harsh, {b}."],
        ["Such faith in us, {c}. Truly touching.", "You're on dish duty now, {c}.",
         "You'll be asking for seconds, {c}."],
    ],
    "music": [
        ["{b}, who gave you control of the speaker?", "{b}, can we please hear a different song?",
         "{b}, your playlist has been on repeat all day."],
        ["It's called a classic, {a}.", "I'll change it when you learn the words, {a}.",
         "This song got me through finals, {a}."],
        ["It's been eleven times, {b}. I counted.", "I secretly love it, {b}. Don't tell anyone.",
         "Even the neighbors know the chorus now, {b}."],
        ["Nobody asked you to keep score, {c}.", "See, {c} is basically a fan.",
         "Sing it with me or stay quiet, {c}."],
    ],
    "photos": [
        ["{b}, did you see the old family photos?", "{b}, remember your bowl haircut?",
         "{b}, I found the video of you at your birthday."],
        ["Burn it, {a}. All of it.", "I was adorable and you know it, {a}.",
         "We agreed never to speak of that, {a}."],
        ["It's already saved on my phone, {b}.", "That haircut was a choice, {b}.",
         "Grandma has it framed by the stairs, {b}."],
        ["Delete it and I'll owe you, {c}.", "You had braces and a cape, {c}. Careful.",
         "This family keeps far too many receipts, {c}."],
    ],
    "cards": [
        ["{b}, ready to lose at cards tonight?", "{b}, you owe me a rematch.",
         "{b}, are we playing fair this time?"],
        ["I never lose, {a}. I take strategic breaks.", "Bring it on, {a}. I've been practicing.",
         "Define fair, {a}."],
        ["Check {b}'s sleeves first.", "You practiced against yourself and still lost, {b}.",
         "Last time there were five aces, {b}."],
        ["That was one time, {c}.", "Deal yourself in, {c}, if you're so sure.",
         "See, {c} gets it. Watch closely."],
    ],
    "school": [
        ["{b}, how was that presentation you were stressing about?", "{b}, did you ever finish your project?",
         "{b}, how's your new class going?"],
        ["We don't talk about it, {a}.", "Surprisingly good, {a}. I only panicked twice.",
         "I finished it at three in the morning, {a}."],
        ["You practiced it on the dog, {b}. I saw.", "Twice is a personal record, {b}.",
         "You said you'd start early this year, {b}."],
        ["The dog gave great feedback, {c}.", "Thank you for the support, {c}, I think.",
         "Early is a state of mind, {c}."],
    ],
    "phone": [
        ["{b}, why is your phone at one percent?", "{b}, did you bring a charger this time?",
         "{b}, you've been on that phone all evening."],
        ["I like to live dangerously, {a}.", "I was going to borrow yours, {a}.",
         "I'm doing very important scrolling, {a}."],
        ["You're not touching my charger, {b}.", "You've borrowed every charger in this house, {b}.",
         "You were watching otter videos, {b}."],
        ["Share with your family, {c}. It's a holiday.", "Otters are important, {c}.",
         "Fine, {c}, I'll look up from the screen."],
    ],
    "blanket": [
        ["{b}, is that my blanket?", "{b}, where did all the soft blankets go?",
         "{b}, you're wearing my hoodie, aren't you?"],
        ["It was unattended, {a}.", "Finders keepers, {a}. That's the law.",
         "I'm only keeping it warm for you, {a}."],
        ["I watched {b} build a whole nest.", "That's the third thing you've borrowed today, {b}.",
         "You look very cozy for an innocent person, {b}."],
        ["Stop helping, {c}.", "There's room in the nest, {c}, if you behave.",
         "Call it a long-term loan, {c}."],
    ],
    "pets": [
        ["{b}, would you rather have a duck or a goat?", "{b}, should we convince someone to get a puppy?",
         "{b}, what would you name a pet frog?"],
        ["Something that bites only you, {a}.", "I'd name it Sir Reginald, {a}.",
         "Yes, {a}, and it sleeps in my room."],
        ["You couldn't keep a cactus alive, {b}.", "I support this plan completely, {b}.",
         "Who's cleaning up after it, {b}?"],
        ["That cactus had problems before me, {c}.", "Congratulations, {c}, you're the official pet sitter.",
         "We'll figure out the details later, {c}."],
    ],
    "trip": [
        ["{b}, where are we going for the next family trip?", "{b}, beach or mountains next time?",
         "{b}, are you coming on the road trip?"],
        ["Anywhere with a real bed, {a}.", "The beach, {a}. I have sandcastles to build.",
         "Only if I get the window seat, {a}."],
        ["You complained about sand for a week, {b}.", "The window seat has been taken for years, {b}.",
         "Last trip you packed nine pairs of socks, {b}."],
        ["Preparation is a virtue, {c}.", "We'll draw straws for it, {c}.",
         "I've grown since then, {c}. A little."],
    ],
    "talent": [
        ["{b}, show everyone your new hidden talent.", "{b}, is it true you can juggle now?",
         "{b}, you said you had a magic trick."],
        ["It needs a dramatic mood, {a}.", "I can juggle two things, {a}, very slowly.",
         "Give me a spoon and some silence, {a}."],
        ["Two things is just holding them, {b}.", "Please step away from the lamp, {b}.",
         "I've waited all week for this, {b}."],
        ["Art is never understood in its time, {c}.", "Watch and be amazed, {c}.",
         "The lamp will be perfectly fine, {c}."],
    ],
    "dance": [
        ["{b}, I challenge you to a dance battle.", "{b}, teach me that dance you keep doing.",
         "{b}, was that dancing earlier?"],
        ["You're not ready for this, {a}.", "It takes years of practice, {a}.",
         "I was stretching, {a}. Aggressively."],
        ["It looked like a bee was chasing you, {b}.", "I'll be the judge, and I can't be bribed, {b}.",
         "Somebody film this, please. Go on, {b}."],
        ["Put that phone away, {c}.", "Jealousy isn't a good look, {c}.",
         "You're up next, {c}. No escape."],
    ],
    "chores": [
        ["{b}, it's your turn to do the dishes.", "{b}, weren't you supposed to take out the trash?",
         "{b}, who volunteered you to set the table?"],
        ["I did it last time, {a}. In spirit.", "I'm on a very important break, {a}.",
         "I'll trade you for literally any other job, {a}."],
        ["I have the chore chart right here, {b}.", "That break started before lunch, {b}.",
         "I'll do it for two snacks, {b}."],
        ["Who gave you a chart, {c}?", "That's robbery, {c}, and I accept.",
         "Snitching isn't very festive, {c}."],
    ],
    "nickname": [
        ["{b}, I've decided you need a new nickname.", "{b}, how did you get your old nickname again?",
         "{b}, can I call you Captain Crumbs?"],
        ["Choose carefully, {a}. I remember things.", "We buried that story, {a}.",
         "Only if I get to name you too, {a}."],
        ["I have a list ready for {b}.", "I was there, and it involved soup, {b}.",
         "It suits you more than you think, {b}."],
        ["Hand over that list, {c}.", "Soup is off limits, {c}.",
         "Your turn is coming, {c}."],
    ],
    "bet": [
        ["{b}, bet you can't stay quiet for five minutes.", "{b}, I bet I can stay up later than you.",
         "{b}, want to bet on who falls asleep first?"],
        ["You're on, {a}. Loser makes breakfast.", "I've never lost a bet, {a}, that I remember.",
         "I don't gamble with amateurs, {a}."],
        ["I'll keep time. Good luck, {b}.", "You yawned twice already, {b}.",
         "I want breakfast either way, {b}."],
        ["You'd better be a fair referee, {c}.", "Those were tactical yawns, {c}.",
         "Then start a list of breakfast orders, {c}."],
    ],
}

# ---- Right after something happens. {v} is who just left the game. ----------
REACTIONS = {
    "murdered": [
        [("a", "Somebody check on the others. {v} is gone."),
         ("b", "Already counting heads, {a}. Stay with me.")],
        [("a", "I was going to tell {v} something tonight."),
         ("b", "Hold on to it, {a}. We'll say it for {v_him} after this.")],
        [("a", "Who saw {v} last? Think."),
         ("b", "I don't know, {a}, and that scares me.")],
        [("a", "{v} would've solved this by now."),
         ("b", "Then let's think like {v_him}, {a}.")],
        [("a", "Nope. I'm not okay. {v}? Really?"),
         ("b", "Come here, {a}. Nobody has to be okay yet.")],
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
        [("a", "{v}, you look like you saw a ghost."),
         ("v", "Close enough, {a}. My knees are still shaking."),
         ("b", "Sit down, both of you. I'll get water.")],
        [("a", "Somebody in here saved {v}."),
         ("v", "And somebody else tried not to, {a}."),
         ("a", "I hadn't thought of it that way.")],
        [("a", "You're really alive, {v}!"),
         ("v", "Last time I checked, {a}. Please don't squeeze so hard.")],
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
        [("a", "Did you see the look {v} gave us?"),
         ("b", "I'll be seeing it all night, {a}.")],
        [("a", "I voted for {v}, and I feel awful."),
         ("b", "You weren't alone, {a}. We all have to live with it.")],
        [("a", "{v} told us the whole time."),
         ("b", "And we didn't listen, {a}. Let's listen now.")],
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
        [("a", "Well, that was a whole lot of nothing."),
         ("b", "Not nothing, {a}. Watch who seemed relieved.")],
        [("a", "I honestly couldn't pick anyone."),
         ("b", "You'll have to soon, {a}. We're running out of nights.")],
        [("a", "Another night with the murderer. Wonderful."),
         ("b", "Then sit where I can see you, {a}.")],
        [("a", "So nobody can agree. Great."),
         ("b", "Then stop arguing in circles, {a}, and pick a name.")],
        [("a", "I didn't want to send the wrong person home."),
         ("b", "I get it, {a}, but waiting isn't free.")],
        [("a", "Somebody here is loving how confused we are."),
         ("b", "Then let's be less confused, {a}. Start talking.")],
        [("a", "We split the vote. The murderer must be thrilled."),
         ("b", "Which is why I'm watching faces, {a}. All of them.")],
    ],
}

# ---- Asking Jill. {t} is who she names, {a} is who asked. ----------------------
QUESTIONS = [
    "Jill, you've been watching everyone. Who do you think it is?", "Jill, give us your honest guess.",
    "Jill, who's at the top of your list?", "You're the observant one, Jill. Who did it?",
]
ANSWERS = [
    "If you're making me pick, I'd say {t}.", "Honestly? My guess is {t}.",
    "I've been watching, and it's {t} for me.", "Right now I'm leaning toward {t}.",
]
SHRUGS = [
    "I honestly don't have a pick, {a}.", "Could be anyone, {a}. I really don't mind.",
    "No idea, {a}. I'm fine with whatever you all decide.", "I'd rather not guess, {a}. It's all the same to me.",
]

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
    "you changed seats the moment the lights came back.", "you keep answering questions with questions.",
    "you were the only one who didn't scream.", "your hands haven't stopped fidgeting.",
    "you were way too helpful all of a sudden.", "you disappeared to get a drink and came back empty-handed.",
    "you keep trying to change the subject.", "you had a whole explanation ready before anyone asked.",
    "you won't sit with your back to any of us, and that's new.", "you knew which way to run.",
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
    "{a}, I was looking for my other sock. Very serious business.", "Seriously, {a}? After everything we've shared?",
    "I froze, {a}. That's not the same as guilty.", "{a}, I talk too much to keep a secret like this.",
    "Ask me anything, {a}. My answers won't change.", "You're scared, {a}. So am I. That's all this is.",
    "I'll stay right next to you, {a}, so you can see for yourself.", "{a}, I was the one asking everyone to stay together.",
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
    "I keep hearing creaks. Is that only me?", "Someone lock the back door, please.",
    "Let's think about who had the chance, not who's loudest.", "I'd like one quiet minute to think.",
    "Family game night is cancelled forever after this.", "Nobody's going to the bathroom alone. Sorry.",
    "Trust your gut, but check it twice.", "I'm too scared to even be hungry.",
]
