"""Generated, neutral one-sentence context for each passage of the Gita.

THESE SENTENCES ARE GENERATED (written for this database), NOT SOURCE TEXT.
Every record that uses one carries "context_generated": true. They summarise what is
happening in the passage (who is speaking, about what) without quoting or
interpreting the verses. Each entry covers an inclusive verse range in one chapter;
together they must cover all 700 verses exactly once (checked below and in
scripts/validate.py).
"""

RANGES = [
    # Chapter 1
    (1, 1, 1, "Dhritarashtra asks Sanjaya what his sons and the sons of Pandu did when they gathered for battle at Kurukshetra."),
    (1, 2, 2, "Sanjaya begins his report: seeing the Pandava army drawn up, Duryodhana approaches his teacher Drona."),
    (1, 3, 11, "Within Sanjaya's report, Duryodhana speaks to Drona, naming the leading warriors of both armies."),
    (1, 12, 19, "Sanjaya describes Bhishma sounding his conch, followed by the warriors of both armies sounding theirs."),
    (1, 20, 20, "Sanjaya relates how Arjuna, seeing Dhritarashtra's sons drawn up, lifts his bow as the fighting is about to begin."),
    (1, 21, 21, "Sanjaya says Arjuna turns to Krishna, and Arjuna asks him to place his chariot between the two armies."),
    (1, 22, 23, "Arjuna asks to see the warriors who have gathered to fight on the side of Dhritarashtra's son."),
    (1, 24, 27, "Sanjaya describes Krishna placing the chariot between the armies, where Arjuna sees relatives, teachers and friends on both sides."),
    (1, 28, 28, "Sanjaya says that Arjuna, overcome by pity, begins to speak about seeing his kinsmen ready for battle."),
    (1, 29, 35, "Arjuna describes his physical distress and says he does not wish to kill his kinsmen, even for a kingdom."),
    (1, 36, 46, "Arjuna argues that killing kinsmen would bring sin and the ruin of family traditions, and says he would rather be killed unresisting."),
    (1, 47, 47, "Sanjaya reports that Arjuna puts down his bow and arrows and sits down in the chariot, overcome by grief."),
    # Chapter 2
    (2, 1, 1, "Sanjaya relates that Krishna speaks to Arjuna, who is overcome by pity and in tears."),
    (2, 2, 3, "Krishna questions Arjuna's despondency and urges him to stand up."),
    (2, 4, 8, "Arjuna explains his reluctance to fight Bhishma and Drona, admits his confusion, and asks Krishna as a disciple for guidance."),
    (2, 9, 10, "Sanjaya reports that Arjuna says he will not fight and falls silent, and that Krishna begins to reply."),
    (2, 11, 30, "Krishna begins his teaching by distinguishing the imperishable embodied self from the perishable body."),
    (2, 31, 38, "Krishna speaks of Arjuna's duty as a warrior and of the consequences of abandoning the battle."),
    (2, 39, 53, "Krishna turns to the discipline of action performed without attachment to its results."),
    (2, 54, 54, "Arjuna asks how a person of steady wisdom is described and how such a person speaks, sits and moves."),
    (2, 55, 72, "Krishna describes the person of steady wisdom, who has mastered the senses and is free from craving."),
    # Chapter 3
    (3, 1, 2, "Arjuna asks why, if knowledge is better than action, Krishna urges him to a terrible action, and asks for one clear teaching."),
    (3, 3, 9, "Krishna explains that no one can remain entirely without action and recommends action done as sacrifice."),
    (3, 10, 16, "Krishna describes the cycle of sacrifice established at creation and the duty to keep it turning."),
    (3, 17, 26, "Krishna says the wise should keep acting without attachment for the welfare of the world, citing Janaka and his own example."),
    (3, 27, 35, "Krishna explains that actions are carried out by the qualities of nature and says one's own duty is better than another's."),
    (3, 36, 36, "Arjuna asks what drives a person to do wrong, even against their will."),
    (3, 37, 43, "Krishna names desire and anger as the enemy and describes how to overcome it."),
    # Chapter 4
    (4, 1, 3, "Krishna says he taught this discipline long ago to Vivasvat, and that it was handed down until it was lost over time."),
    (4, 4, 4, "Arjuna asks how Krishna could have taught Vivasvat, who was born long before him."),
    (4, 5, 15, "Krishna speaks of his many births, of his coming in age after age to protect dharma, and of action that does not bind him."),
    (4, 16, 24, "Krishna discusses action, inaction and wrong action, and acting without attachment."),
    (4, 25, 33, "Krishna describes various kinds of sacrifice and says the sacrifice of knowledge is the highest."),
    (4, 34, 42, "Krishna urges Arjuna to learn from those who know, praises knowledge as purifying, and tells him to cut through doubt and stand up."),
    # Chapter 5
    (5, 1, 1, "Arjuna asks which is better, renouncing action or the discipline of action."),
    (5, 2, 12, "Krishna says both lead to the highest good but the discipline of action is better, and describes acting without attachment."),
    (5, 13, 26, "Krishna describes the self-controlled person who sees all beings equally, finds happiness within, and attains peace."),
    (5, 27, 29, "Krishna outlines a meditative practice and says that one who knows him as the friend of all beings attains peace."),
    # Chapter 6
    (6, 1, 9, "Krishna defines the true renouncer and yogi and describes self-mastery and equanimity."),
    (6, 10, 17, "Krishna gives instructions for meditation, including the seat, the posture, and moderation in food and sleep."),
    (6, 18, 32, "Krishna describes the settled mind of the yogi and the yogi who sees the self in all beings."),
    (6, 33, 34, "Arjuna says he cannot see how such equanimity can last, since the mind is restless and hard to control."),
    (6, 35, 36, "Krishna agrees that the mind is hard to restrain but says it can be controlled through practice and dispassion."),
    (6, 37, 39, "Arjuna asks what becomes of a person who has faith but does not reach perfection in yoga."),
    (6, 40, 47, "Krishna answers that such a person is not lost but is reborn in good circumstances to continue, and praises the yogi devoted to him."),
    # Chapter 7
    (7, 1, 7, "Krishna begins to describe knowledge of himself, his lower and higher natures, and himself as the source of all."),
    (7, 8, 12, "Krishna lists ways in which he is present in the world as its essence."),
    (7, 13, 19, "Krishna speaks of the deluding power of the three qualities and of four kinds of people who worship him."),
    (7, 20, 30, "Krishna discusses the worship of other deities and says those who know him fully remain with him at death."),
    # Chapter 8
    (8, 1, 2, "Arjuna asks Krishna to explain Brahman, adhyatma, karma, adhibhuta and adhidaiva, and how he is to be known at the time of death."),
    (8, 3, 4, "Krishna briefly defines the terms Arjuna asked about."),
    (8, 5, 16, "Krishna teaches that what one thinks of at death determines what one reaches, and describes meditation at the time of departure."),
    (8, 17, 22, "Krishna describes the day and night of Brahma, the cycles of manifestation and dissolution, and the unmanifest beyond them."),
    (8, 23, 28, "Krishna describes the two paths taken at death, one without return and one with return, and says the yogi who knows them is not deluded."),
    # Chapter 9
    (9, 1, 10, "Krishna announces a royal, secret knowledge and describes how all beings rest in him while he is not bound by them."),
    (9, 11, 19, "Krishna contrasts those who disregard him with the great-souled who worship him, and names himself in many forms."),
    (9, 20, 25, "Krishna speaks of those who seek heaven through Vedic ritual and of what different kinds of worshippers attain."),
    (9, 26, 34, "Krishna says he accepts even a leaf or water offered with devotion, and urges Arjuna to dedicate everything to him."),
    # Chapter 10
    (10, 1, 11, "Krishna says neither gods nor sages know his origin, and describes how he supports those devoted to him."),
    (10, 12, 18, "Arjuna acknowledges Krishna as the supreme Brahman and asks him to describe his manifestations in full."),
    (10, 19, 42, "Krishna names his chief manifestations among beings and things, and concludes that a fraction of himself sustains the universe."),
    # Chapter 11
    (11, 1, 4, "Arjuna says his delusion is gone and asks to see Krishna's sovereign form, if that is possible."),
    (11, 5, 8, "Krishna tells Arjuna to behold his many divine forms and gives him divine sight to do so."),
    (11, 9, 14, "Sanjaya describes to Dhritarashtra the universal form that Krishna reveals, and Arjuna's awe-struck response."),
    (11, 15, 31, "Arjuna describes what he sees in the universal form, including the warriors of both armies entering its mouths, and asks who Krishna is."),
    (11, 32, 34, "Krishna declares himself to be Time, the destroyer of worlds, and tells Arjuna that the warriors are already slain and he is only the instrument."),
    (11, 35, 35, "Sanjaya describes Arjuna, trembling and with joined palms, bowing and speaking to Krishna again."),
    (11, 36, 46, "Arjuna praises Krishna, asks forgiveness for past familiarity, and asks to see his four-armed form again."),
    (11, 47, 49, "Krishna tells Arjuna that no one else has seen this form and asks him to put aside his fear."),
    (11, 50, 50, "Sanjaya relates that Krishna resumes his gentle form and reassures Arjuna."),
    (11, 51, 51, "Arjuna says that seeing Krishna's gentle human form again, he has regained his composure."),
    (11, 52, 55, "Krishna says the form Arjuna saw is very hard to see and can be known only through single-minded devotion."),
    # Chapter 12
    (12, 1, 1, "Arjuna asks who knows yoga better: devotees who worship Krishna, or those who worship the imperishable and unmanifest."),
    (12, 2, 12, "Krishna answers, describing the path of devotion and a series of alternatives for those unable to follow it."),
    (12, 13, 20, "Krishna describes the qualities of the devotee who is dear to him."),
    # Chapter 13
    (13, 1, 6, "Krishna defines the body as the field and himself as the knower of the field, and lists what the field consists of."),
    (13, 7, 11, "Krishna lists the qualities that make up knowledge."),
    (13, 12, 18, "Krishna describes that which is to be known, the beginningless supreme Brahman."),
    (13, 19, 34, "Krishna discusses prakriti and purusha and the vision of one who sees the supreme Lord dwelling equally in all beings."),
    # Chapter 14
    (14, 1, 4, "Krishna introduces a supreme knowledge and describes himself as the father of all beings."),
    (14, 5, 18, "Krishna describes the three qualities of nature, sattva, rajas and tamas, and how each binds and shows itself."),
    (14, 19, 20, "Krishna says that one who goes beyond the three qualities attains immortality."),
    (14, 21, 21, "Arjuna asks the marks and conduct of one who has gone beyond the three qualities, and how this is achieved."),
    (14, 22, 27, "Krishna describes the person who has gone beyond the qualities and says unwavering devotion leads there."),
    # Chapter 15
    (15, 1, 6, "Krishna describes the world as an inverted ashvattha tree to be cut down by detachment, and the abode from which there is no return."),
    (15, 7, 11, "Krishna describes the individual self as a portion of himself that passes from body to body together with the senses."),
    (15, 12, 15, "Krishna describes his presence in the light of the sun and moon, in what nourishes living things, and in all hearts."),
    (15, 16, 20, "Krishna describes the perishable and imperishable persons and himself as the supreme person beyond both."),
    # Chapter 16
    (16, 1, 5, "Krishna lists the qualities of the divine and the demonic natures and tells Arjuna he is born with the divine."),
    (16, 6, 20, "Krishna describes the outlook and fate of people of demonic nature."),
    (16, 21, 24, "Krishna names desire, anger and greed as the three gates to hell and urges following scripture as the guide to action."),
    # Chapter 17
    (17, 1, 1, "Arjuna asks about those who worship with faith while setting aside the rules of scripture."),
    (17, 2, 6, "Krishna says faith is of three kinds according to a person's nature, and describes the worship and austerity of each kind."),
    (17, 7, 10, "Krishna describes the three kinds of food preferred by people of each quality."),
    (17, 11, 22, "Krishna describes the three kinds of sacrifice, austerity and giving."),
    (17, 23, 28, "Krishna explains the words Om Tat Sat and their use in sacrifice, austerity and giving."),
    # Chapter 18
    (18, 1, 1, "Arjuna asks about the true nature of renunciation (sannyasa) and of relinquishment (tyaga)."),
    (18, 2, 12, "Krishna sets out several views and his own: sacrifice, giving and austerity should be performed, giving up attachment and the fruits."),
    (18, 13, 18, "Krishna lists the five factors of every action and says one free from ego is not bound by action."),
    (18, 19, 40, "Krishna classifies knowledge, action, the agent, understanding, steadiness and happiness according to the three qualities."),
    (18, 41, 48, "Krishna describes the duties of the four varnas as arising from their natures and says perfection is reached through one's own duty."),
    (18, 49, 60, "Krishna describes how one free from attachment attains Brahman and supreme devotion, and says Arjuna's own nature will compel him to act."),
    (18, 61, 66, "Krishna says the Lord dwells in the hearts of all beings, leaves the decision to Arjuna after reflection, and gives a final instruction to take refuge in him."),
    (18, 67, 71, "Krishna speaks of who should and should not be taught this, and of the merit of studying and hearing it."),
    (18, 72, 72, "Krishna asks whether Arjuna has listened attentively and whether his delusion has been dispelled."),
    (18, 73, 73, "Arjuna says his delusion is gone and his memory regained, and that he will do as Krishna says."),
    (18, 74, 78, "Sanjaya, ending his report to Dhritarashtra, describes his wonder at the dialogue and says that fortune and victory are where Krishna and Arjuna are."),
]

_INDEX = {}
for _ch, _a, _b, _text in RANGES:
    for _v in range(_a, _b + 1):
        if (_ch, _v) in _INDEX:
            raise ValueError(f"context ranges overlap at {_ch}.{_v}")
        _INDEX[(_ch, _v)] = _text


def context_for(ch, v):
    try:
        return _INDEX[(ch, v)]
    except KeyError:
        raise KeyError(f"no generated context for {ch}.{v}") from None
