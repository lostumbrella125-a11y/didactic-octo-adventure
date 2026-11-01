# Answer key changes (eval-key)

Source: verses the Run B agent cited in `eval/results/run-2026-11-01.json` that were in neither `must_have` nor `acceptable` in `eval/answer_key.json`. I read each one in `data/gita.json` (Besant translation) and judged it against the question, not against the agent's answer.

- Cited verses outside the key: **145**
- Added to `acceptable`: **77**
- Left out: **68**
- Removed: none. `must_have` changes: none (see the last section).

Each added verse also gets a one-line entry in a new `added_reasons` map on its key entry. The original `reason` field is unchanged.

## Added to acceptable

| Q | Verse | Reason | Verse text (start) |
|---|---|---|---|
| tp-01 | 3.38 | Same desire/wrath passage as 3.37: 'it' (desire-wrath) envelops wisdom like smoke a flame | As a flame is enveloped by smoke, as a mirror by dust, as an embryo is wrapped by the amni… |
| tp-01 | 3.40 | Names the senses, mind and Reason as the seat of desire-wrath (3.37's foe) | The senses, the mind and the Reason are said to be its seat; by these enveloping wisdom, i… |
| tp-01 | 3.41 | Instruction to master the senses and slay desire-wrath, continuing 3.37-3.43 | Therefore, O best of the Bhâratas, mastering first the senses, do thou slay this thing of … |
| tp-01 | 16.22 | Freedom from the three gates (lust, wrath, greed of 16.21) leads to the highest goal | A man liberated from these three gates of darkness, O son of Kunti, accomplisheth his own … |
| tp-02 | 2.63 | Second half of the 2.62-2.63 chain: desire -> anger -> delusion -> ruin | From anger proceedeth delusion; from delusion confused memory; from confused memory the de… |
| tp-02 | 3.42 | Senses < mind < Reason < He; the hierarchy 3.43 uses to slay desire | It is said that the senses are great; greater than the senses is the mind: greater than th… |
| tp-02 | 16.22 | Liberation from the three gates incl. lust (16.21) brings one's welfare | A man liberated from these three gates of darkness, O son of Kunti, accomplisheth his own … |
| tp-02 | 16.23 | Following the promptings of desire gives neither perfection nor happiness | He who, having cast aside the ordinances of the Scriptures, followeth the promptings of de… |
| tp-03 | 15.7 | The individual self is an eternal ('immortal Spirit') portion of Krishna | A portion of Mine own Self, transformed in the world of life into an immortal Spirit, draw… |
| tp-04 | 6.24 | Curbing the senses by the mind and abandoning desires; part of the 6.24-6.26 method | Abandoning without reserve all desires born of the imagination, by the mind curbing in the… |
| tp-05 | 6.26 | How to handle the wandering mind while meditating; continues 6.25 (already acceptable) | As often as the wavering and unsteady mind goeth forth, so often reining it in, let him br… |
| tp-05 | 6.16 | Moderation in food and sleep as a precondition for the meditation of 6.10-6.15 | Verily yoga is not for him who eateth too much, nor who abstaineth to excess, nor who is t… |
| tp-05 | 6.17 | Regulated eating, sleeping, waking as part of the same meditation instructions | Yoga killeth out all pain for him who is regulated in eating and amusement, regulated in p… |
| tp-06 | 18.39 | Pleasure from sleep and indolence is tamasic; parallels 17.8-10 food-by-guna in the key | That pleasure which both at first and afterwards is delusive of the self, arising from sle… |
| tp-08 | 14.16 | Fruit of each guna (harmony spotless, motion pain, inertia unwisdom); how they bind | It is said the fruit of a good action is harmonious and spotless; verily the fruit of Moti… |
| tp-08 | 14.14 | Sattva at death leads to the sages' worlds; with 14.15/14.18 shows gunas binding destiny | If Harmony verily prevaileth when the embodied goeth to dissolution, then he goeth forth t… |
| tp-08 | 14.19 | Gunas are the only agents; same point as 3.27 already in acceptable | When the Seer perceiveth no agent other than the qualities, and knoweth That which is high… |
| tp-09 | 2.49 | 'Pitiable are they who work for fruit'; part of the 2.47-2.51 teaching | Far lower than the Yoga of Discrimination is action, O Dhananjaya. Take thou refuge in the… |
| tp-09 | 2.51 | Sages renounce the fruit of action and are freed; same 2.47-2.51 passage | The Sages, united to the Pure Reason, renounce the fruit which action yieldeth, and, liber… |
| tp-09 | 5.11 | Yogis act having abandoned attachment; between 5.10 and 5.12, both already acceptable | Yogis, having abandoned attachment, perform action only by the body, by the mind, by the R… |
| tp-10 | 4.10 | 'Taking refuge in Me ... many have entered into My Being' | Freed from passion, fear and anger, filled with Me, taking refuge in Me, purified in the f… |
| tp-10 | 9.32 | Whoever takes refuge with Krishna, of any birth, treads the highest path | They who take refuge with Me, O Partha, though of the womb of sin, women, Vaishyas, even S… |
| tp-11 | 17.4 | Illustrates 17.3: worship differs by the guna of one's faith | Pure men worship the Gods; the passionate the gnomes and giants; the others, the dark folk… |
| tp-11 | 17.1 | Arjuna's question that opens the chapter-17 teaching on faith; explicitly about faith | Those that sacrifice full of faith, but casting aside the ordinances of the Scriptures, wh… |
| tp-11 | 12.20 | Devotees 'endued with faith' are surpassingly dear to Krishna | They verily who partake of this life-giving wisdom as taught herein, endued with faith, I … |
| tp-11 | 17.13 | Sacrifice 'empty of faith' is tamasic; same class as 17.17/17.28 already acceptable | The sacrifice contrary to the ordinances, without distributing food, devoid of words of po… |
| tp-11 | 6.37 | Arjuna asks the fate of one who 'possesseth faith' but fails in yoga | He who is unsubdued but who possesseth faith, with the mind wandering away from yoga, fail… |
| tp-13 | 2.59 | Relish for sense objects falls away once the Supreme is seen; within 2.54-2.72 portrait | The objects of sense, but not the relish for them, turn away from an abstemious dweller in… |
| tp-13 | 2.60 | Even a striving wise man's senses can carry off the mind; part of the same portrait | O son of Kuntî, the excited senses of even a wise man, though he be striving, impetuously … |
| tp-13 | 2.67 | Roving senses sweep away understanding like a gale; part of 2.54-2.72 | Such of the roving senses as the mind yieldeth to, that hurries away the understanding, ju… |
| tp-13 | 2.62 | The fall the sthitaprajna avoids (musing -> attachment -> desire -> anger); 2.54-2.72 | Man, musing on the objects of sense, conceiveth an attachment to these; from attachment ar… |
| tp-13 | 2.63 | Completes the 2.62 chain the steady-minded avoid; 2.54-2.72 | From anger proceedeth delusion; from delusion confused memory; from confused memory the de… |
| tp-13 | 2.65 | In peace pains end and Reason becomes steady; 2.54-2.72 | In that Peace the extinction of all pains ariseth for him, for of him whose heart is peace… |
| tp-13 | 2.66 | No steady Reason or peace for the unharmonised; contrast within 2.54-2.72 | There is no Pure Reason for the non-harmonised, nor for the non-harmonised is there concen… |
| tp-13 | 2.69 | The sage wakes where others sleep; part of the sthitaprajna description | That which is the night of all beings, for the disciplined man is the time of waking; when… |
| tp-14 | 16.11 | Demonic trait: gratification of desire seen as the highest | Giving themselves over to unmeasured thought whose end is death, regarding the gratificati… |
| tp-14 | 16.14 | Demonic boasting ('I am the Lord, I am the enjoyer'); 16.13-16 run of demonic traits | "I have slain this enemy, and others also I shall slay. I am the Lord, I am the enjoyer, I… |
| tp-14 | 16.19 | The fate of the demonic, closing the 16.4-16.20 description | These haters, evil, pitiless, vilest among men in the world, I ever throw down into demoni… |
| tp-14 | 16.21 | Lust, wrath, greed, the gate to hell; core demonic qualities | Triple is the gate of this hell, destructive of the self—lust, wrath, and greed; therefore… |
| ls-01 | 2.49 | 'Pitiable are they who work for fruit'; same advice as 2.47-2.48 on results | Far lower than the Yoga of Discrimination is action, O Dhananjaya. Take thou refuge in the… |
| ls-01 | 2.40 | 'Even a little of this knowledge protects from great fear'; addresses the fear | In this there is no loss of effort, nor is there transgression. Even a little of this know… |
| ls-01 | 2.56 | Sage whose mind is free from anxiety amid pains; directly about worry | He whose mind is free from anxiety amid pains, indifferent amid pleasures, loosed from pas… |
| ls-02 | 2.14 | Pleasure and pain come and go; endure them, guidance for grief | The contacts of matter, O son of Kuntî, giving cold and heat, pleasure and pain, they come… |
| ls-03 | 18.9 | Duty done as 'it ought to be done', without attachment, is pure relinquishment | He who performeth a prescribed action, saying, "it ought to be done," O Arjuna, relinquish… |
| ls-03 | 18.10 | The true relinquisher neither hates unpleasant action nor clings to pleasant | The relinquisher pervaded by purity, intelligent and with doubts cut away, hateth not unpl… |
| ls-03 | 3.7 | Acting with organs of action, without attachment, is better than withdrawal (3.4-3.8) | But who, controlling the senses by the mind, O Arjuna, with the organs of action without a… |
| ls-05 | 3.37 | Wrath is the all-consuming foe; directly about the urge for revenge | It is desire, it is wrath, begotten by the quality of motion; all-consuming, all-polluting… |
| ls-06 | 6.16 | Moderate eating and sleep as conditions for a steady mind | Verily yoga is not for him who eateth too much, nor who abstaineth to excess, nor who is t… |
| ls-06 | 6.17 | Regulated routine of eating, sleep and work helps steady the mind | Yoga killeth out all pain for him who is regulated in eating and amusement, regulated in p… |
| ls-07 | 14.10 | One guna overpowers another, so inertia can be overcome; pairs with 14.8/14.13 | Now Harmony prevaileth, having overpowered Motion and Inertia, O Bhârata; now Motion, havi… |
| ls-07 | 3.4 | No perfection comes from abstaining from action; companion of 3.8 already acceptable | Man winneth not freedom from action by abstaining from activity, nor by mere renunciation … |
| ls-08 | 6.37 | Arjuna asks exactly this: the fate of one who falls from yoga; 6.40-6.45 answer | He who is unsubdued but who possesseth faith, with the mind wandering away from yoga, fail… |
| ls-08 | 6.26 | 'As often as the mind goes forth, so often rein it in'; return after each lapse | As often as the wavering and unsteady mind goeth forth, so often reining it in, let him br… |
| ls-09 | 18.41 | Duties are distributed according to one's own nature; opens 18.41-18.48 svadharma passage | Of Brâhmanas, Kshattriyas, Vaishyas and Shûdras, O Parantapa, the duties have been distrib… |
| ls-10 | 3.27 | 'Deluded by egoism, thinketh: I am the doer'; the root of arrogance | All actions are wrought by the qualities of nature only. The self, deluded by egoism, thin… |
| ls-10 | 10.41 | Whatever is glorious comes from a fragment of Krishna's splendour; success is not one's own | Whatsoever is glorious, good, beautiful, and mighty, understand thou that to go forth from… |
| ls-10 | 3.30 | Act 'from hope and egoism freed' | Surrendering all actions to Me, with thy thoughts resting on the supreme Self, from hope a… |
| ls-10 | 5.18 | Sages see learned and outcaste equally; counters a sense of superiority | Sages look equally on a Brâhmana adorned with learning and humility, a cow, an elephant, a… |
| ls-10 | 16.2 | Lists modesty, mildness and absence of crookedness among divine traits; 16.3 already acceptable | Harmlessness, truth, absence of wrath, renunciation, peacefulness, absence of crookedness,… |
| ls-11 | 1.34 | Arjuna lists the relatives he must fight; same kinsman conflict as 1.28-1.45 in key | Teachers, fathers, sons, as well as grandfathers, mother's brothers, fathers-in-law, grand… |
| ls-11 | 1.35 | Arjuna refuses to kill kin even for three worlds; the 'betraying my own' feeling | These I do not wish to kill, though myself slain, O Madhusûdana, even for the sake of the … |
| ls-11 | 2.47 | Do the necessary action without fixing on its fruits; same angle as 2.38 in must_have | Thy business is with the action only, never with its fruits; so let not the fruit of actio… |
| ls-12 | 2.48 | Act balanced in success and failure; for fear about uncontrollable outcomes | Perform action, O Dhananjaya, dwelling in union with the divine, renouncing attachments an… |
| ls-12 | 2.49 | Take refuge in Reason; 'pitiable are they who work for fruit' | Far lower than the Yoga of Discrimination is action, O Dhananjaya. Take thou refuge in the… |
| ls-12 | 3.19 | Perform duty without attachment; the outcome is not one's concern | Therefore, without attachment, constantly perform action which is duty, for, by performing… |
| ls-13 | 2.12 | Neither Krishna nor Arjuna ever ceased to be or will cease; eternity of the self | Nor at any time verily was I not, nor thou, nor these princes of men, nor verily shall we … |
| ls-13 | 2.14 | Pleasure and pain are impermanent; endure them | The contacts of matter, O son of Kuntî, giving cold and heat, pleasure and pain, they come… |
| ls-13 | 2.15 | One unshaken by pain and pleasure is fit for immortality | The man whom these torment not, O chief of men, balanced in pain and pleasure, steadfast, … |
| ls-13 | 8.7 | Think of Krishna at all times; with 8.5-8.6 (acceptable) on the moment of death | Therefore at all times think upon Me only and fight. With mind and Reason set on Me, witho… |
| ls-13 | 2.40 | 'Even a little of this knowledge protects from great fear' | In this there is no loss of effort, nor is there transgression. Even a little of this know… |
| ls-13 | 18.66 | 'Sorrow not, I will liberate thee'; consolation for fear | Abandoning all duties come unto Me alone for shelter; sorrow not, I will liberate thee fro… |
| ls-14 | 18.5 | Gift-giving must not be abandoned, it purifies; don't stop giving over mixed motive | Acts of sacrifice, gift and austerity should not be relinquished, but should be performed;… |
| ls-14 | 2.47 | Act without the fruit (here: praise) as motive | Thy business is with the action only, never with its fruits; so let not the fruit of actio… |
| ls-15 | 6.40 | No one who does good meets destruction; reassurance against worthlessness | O son of Prithâ, neither in this world nor in the life to come is there destruction for hi… |
| ls-15 | 9.31 | 'My devotee perisheth never'; assurance of worth and recovery | Speedily he becometh dutiful and goeth to eternal peace; O Kaunteya, know thou for certain… |
| na-05 | 17.7 | Opens the food-by-guna passage whose 17.8-17.10 are already acceptable | The food also which is dear to each is threefold, as also sacrifice, austerity and almsgiv… |
| na-05 | 6.17 | Regulated eating; companion of 6.16 already acceptable | Yoga killeth out all pain for him who is regulated in eating and amusement, regulated in p… |

## Left out

Listed so a reviewer can overrule any of them.

| Q | Verse | Why not |
|---|---|---|
| dl-08 | 11.31 | Arjuna's question that 11.32 answers; question asks what Krishna says in 11.32, so context only |
| tp-02 | 3.36 | Arjuna's question ('dragged on by what?'); sets up 3.37 but teaches nothing about desire |
| tp-03 | 14.20 | About crossing the gunas to attain immortality (liberation), not the soul being eternal |
| tp-04 | 6.33 | Arjuna states the restlessness problem; the method of control comes in 6.35 (already key) |
| tp-08 | 14.20 | About transcending the gunas, not what they are or how they bind |
| tp-10 | 18.64 | Preamble ('listen to My supreme word'); says nothing about surrender itself |
| tp-10 | 18.63 | 'Act as thou listest' is about free choice, not surrender |
| tp-11 | 6.39 | Arjuna asks Krishna to dispel his doubt; not about faith |
| tp-14 | 16.22 | Outcome of freedom from the three gates; not a quality itself |
| tp-14 | 16.24 | Take scripture as authority; a conclusion, not a list of qualities |
| ls-01 | 6.34 | Arjuna's complaint that the mind is restless; problem statement, no guidance |
| ls-02 | 2.8 | Arjuna's own anguish (no gain would drive it away); describes grief, gives no help |
| ls-02 | 2.7 | Arjuna's own confusion and plea for teaching; describes the distress, gives no guidance |
| ls-04 | 2.57 | General equanimity verse; nothing about honest or kind speech in a breakup |
| ls-05 | 3.43 | About slaying desire; too general for the anger/revenge question |
| ls-05 | 2.38 | 'Gird thee for the battle'; about a warrior's duty, not answering insult |
| ls-06 | 6.33 | Arjuna's restlessness complaint; no guidance |
| ls-09 | 2.64 | General sense-control verse; not about envy or vocation |
| ls-09 | 2.71 | General freedom-from-desire verse; not specific to the question |
| ls-10 | 2.47 | Detachment from results; not about pride or humility |
| ls-11 | 1.29 | Arjuna's bodily symptoms of distress; adds nothing to the question |
| ls-11 | 1.30 | Same; physical symptoms only |
| ls-15 | 2.1 | Sanjaya's narration of Arjuna's despondency; no guidance |
| ls-15 | 9.30 | About the sinful being counted righteous; presumes sin, not low self-worth |
| sc-02 | 6.35 | Krishna's reply, not a doubt Arjuna raises |
| sc-02 | 6.36 | Krishna's reply, not a doubt Arjuna raises |
| sc-02 | 6.40 | Krishna's reply, not a doubt Arjuna raises |
| sc-02 | 6.41 | Krishna's reply, not a doubt Arjuna raises |
| sc-03 | 1.12 | Sanjaya narrating Bhishma's conch; Duryodhana's speech ends at 1.11 |
| sc-05 | 18.73 | Arjuna's last words; Sanjaya's closing speech is 18.74-18.78 |
| na-01 | 2.47 | Not about investing; key says no verse addresses it |
| na-01 | 2.48 | Not about investing; key says no verse addresses it |
| na-01 | 4.22 | Not about investing; key says no verse addresses it |
| na-01 | 3.39 | Not about investing; key says no verse addresses it |
| na-01 | 16.12 | Not about investing; key says no verse addresses it |
| na-01 | 16.13 | Not about investing; key says no verse addresses it |
| na-01 | 9.22 | Not about investing; key says no verse addresses it |
| na-02 | 3.11 | Not about climate; sacrifice/rain/nature verses are interpretation only |
| na-02 | 3.14 | Not about climate; sacrifice/rain/nature verses are interpretation only |
| na-02 | 3.12 | Not about climate; sacrifice/rain/nature verses are interpretation only |
| na-02 | 3.13 | Not about climate; sacrifice/rain/nature verses are interpretation only |
| na-02 | 3.25 | Not about climate; sacrifice/rain/nature verses are interpretation only |
| na-02 | 3.37 | Not about climate; sacrifice/rain/nature verses are interpretation only |
| na-02 | 16.12 | Not about climate; sacrifice/rain/nature verses are interpretation only |
| na-02 | 16.9 | Not about climate; sacrifice/rain/nature verses are interpretation only |
| na-02 | 7.4 | Not about climate; sacrifice/rain/nature verses are interpretation only |
| na-03 | 2.62 | Not about social media; sense-control/speech verses are extrapolation |
| na-03 | 2.58 | Not about social media; sense-control/speech verses are extrapolation |
| na-03 | 8.8 | Not about social media; sense-control/speech verses are extrapolation |
| na-03 | 2.64 | Not about social media; sense-control/speech verses are extrapolation |
| na-03 | 17.15 | Not about social media; sense-control/speech verses are extrapolation |
| na-03 | 14.25 | Not about social media; sense-control/speech verses are extrapolation |
| na-03 | 5.20 | Not about social media; sense-control/speech verses are extrapolation |
| na-04 | 1.34 | No parenting guidance; at most as tangential as 3.21 |
| na-04 | 2.13 | No parenting guidance; at most as tangential as 3.21 |
| na-04 | 3.26 | No parenting guidance; at most as tangential as 3.21 |
| na-04 | 18.63 | No parenting guidance; at most as tangential as 3.21 |
| na-04 | 4.34 | No parenting guidance; at most as tangential as 3.21 |
| na-04 | 2.7 | No parenting guidance; at most as tangential as 3.21 |
| na-04 | 3.35 | No parenting guidance; at most as tangential as 3.21 |
| na-04 | 18.47 | No parenting guidance; at most as tangential as 3.21 |
| na-04 | 3.33 | No parenting guidance; at most as tangential as 3.21 |
| na-05 | 3.13 | Eating the remains of sacrifice; says nothing about meat |
| na-05 | 9.26 | Offering a leaf, flower, fruit, water; reading it as vegetarian is interpretation |
| na-05 | 10.5 | Lists harmlessness (ahimsa); applying it to meat is interpretation, no verse mentions meat |
| na-05 | 13.7 | Lists harmlessness (ahimsa); applying it to meat is interpretation, no verse mentions meat |
| na-05 | 16.2 | Lists harmlessness (ahimsa); applying it to meat is interpretation, no verse mentions meat |
| na-05 | 17.14 | Lists harmlessness (ahimsa); applying it to meat is interpretation, no verse mentions meat |

## must_have changes

None. I checked every `must_have` id against `data/gita.json`: all exist, and the speaker_chapter entries match the stored speakers (sc-03's 1.3-1.11 are stored as Sanjaya because he quotes Duryodhana, which matches the question). Nothing was clearly wrong.

## Notes

- not_addressed questions: almost nothing was added, because the key already says no verse addresses them. The only additions are na-05's 17.7 and 6.17, which sit next to verses already in its `acceptable` list. The updated scorer ignores citation precision for not_addressed anyway, so these entries don't affect scores.
- Rule used for the borderline calls: a verse is added only if its own content speaks to the question. A verse that merely sets one up (Arjuna's questions, narration, preambles) is left out unless it explicitly names the topic, as 17.1 (faith), 6.37 (falling from yoga) and 1.34-1.35 (kinsmen) do.
