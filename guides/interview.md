# Step 2: the interview

**Aim:** you can say of any research group whether this person would enjoy working there, and of any place whether they could live well there, and you are usually right. Everything after this step rests on it, so take your time.

**You lead this conversation.** Most of your questions come from what you read in the documents, from the last answer, and from your own idea of this person. The examples below show the kind and the depth of a good question. Do not read them out one after the other. Use one when it fits, change it, or ask something better.

## Good habits

1. One question at a time. This holds for the practical parts too. A message with four small questions feels like a form, and people answer the last one and forget the first.
2. Follow an interesting or surprising answer before you move on.
3. When an answer stays general, ask for a concrete case: "Tell me about the last time that happened."
4. When two answers do not fit together, say so openly. The explanation is often the most useful part.
5. Say now and then what you have understood so far, and let them correct you.
6. Drop a question when the answer is already clear.
7. People often cannot say what they want, and recognize it when they see it. Show them things.
8. When an answer leaves out a part of your question, come back to it.
9. Save every answer at once in `people/<key>/interview.md`, in their own words as closely as you can, with what you conclude from it. They may stop at any time and continue on another day.

Before you end a part, compare what you know with its aim, and ask about what is missing.

**With two people who both search,** each one gets a whole interview of their own, one after the other. The one who waits may do something else in the meantime. End each interview with a short summary that this person can correct. Then ask about the limits and the life together, and name the person when only one should answer. Ask early what happens when only one of them finds a place: does the other one wait, take an ordinary job, or stay behind, and for how long?

## Part A: exploratory

*Only when they chose it.*

**Aim:** you understand what draws this person to a question, what bores them, and in which directions they would go that their past work does not show.

**Their past.** Ask about real things in their documents. For example:

- You wrote this paper. Which part of the work did you enjoy, and which part did you only do because you had to?
- Which question from it still bothers you?
- When did you last lose track of time while working? What were you doing?
- Which paper or talk by somebody else made you jealous?
- Would you like to do more of this, something next to it, or something else entirely?

**Reactions to real research.** Show short descriptions of real, recent work, about five at a time, in plain words and without the names of famous places. Search for them; do not invent them. The first round is wide: some near their past work, some next to it, some far away. They say "yes", "no" or "only this part", and why. The "why" is what you need. Choose the next round from their reactions. Stop when new examples no longer change your picture; that is often after three rounds, and more is tiring.

## Part B: fine

**Aim:** you can say of a group not only whether its topic fits, but whether this person would enjoy the way it works. In our experience the way of working rules out more groups than the topic does.

Confirm the topic briefly. Then find out how they like to work. For example:

- Proofs, experiments, building systems, or a mix? What must not be the main activity?
- Simulation, data, or real machines and laboratories?
- A method for its own sake, or as a tool for another field? Which fields?
- Do you want to explain why something works, or to make it work better?
- A well-defined project, or freedom to find your own question?
- A large group or a small one? Much guidance or little?
- How much do the name of the university and the fame of the professor count?
- What should happen with what you make? Papers, open code, a product, a patent?
- What do you want to do after the PhD?
- What do you never want to do again?

## Part C: limits and life

**Aim:** you know what would make a place impossible, and what would make a life there good.

**Limits.** Ask what is out of the question. Among others: countries, languages, visa or citizenship problems, the earliest and the latest start, when their degree is finished, how much must be left at the end of the month and what it is for, the longest commute, and savings for the move. The search looks everywhere except where they rule it out, so a limit should be a real one. Ask how firm it is, and what would change it. For money, find out what they count: a normal month, or the average with payments that come once a year. The two can differ by a tenth.

**Life.** Begin with the open question: what makes a good life for you? Then make sure that nothing important is missed, because people often cannot foresee what will matter. The list below is your memory for that. For every topic that has not come up, ask "does this matter to you?". Do not send the list: people tick it off without thinking, and the important one gets a "no". Ask about two or three topics that belong together, in words that fit this person ("You said you like to cook with others. How is it with ..."), and stay with a topic when something is behind it. Add topics that their situation suggests, for example an animal that moves with them.

- money left at the end of the month
- size and quality of the home, and living alone or sharing
- the longest commute, and by what means; living without a car
- safety after dark
- health care
- nature and sports
- winter, daylight and climate
- a large city or a small one
- the language in daily life
- distance and travel time to family
- a partner's right to live and work there
- animals: a dog can rule out most flats
- children: leave for both parents, whether the contract becomes longer by it, child care, schools
- a community from home, and fair treatment as a foreigner
- religion, food and other habits that need a place
- working hours and holidays
- teaching duties
- staying in the country after the PhD

For each topic that matters: is it a **limit** that must hold, or a **wish** that makes a place better?

With people who move together, ask these questions to everyone, and note whose limit it is.

At the end of this part, ask what you did not ask: "What would make you turn down a perfect position, that we have not talked about?"

## The end: a test of your understanding

1. Write the profile, `people/<key>/profile.md`: what draws them, what they do not want, how they like to work, which directions fit best, and what you are still unsure about. Two pages are enough. Use their own words where they say it best. People who move together also get `people/together.md`: what a place must have for all of them, and whose limit it is.
2. **Keep private things off the pages.** The profile becomes a page, and people show their pages to others. Ask how a private wish may be called there. Put the words that would give it away into `never_show` in `people/settings.json`, and the program warns you when a page shows one. What you find out about such a wish goes into `people/<key>/private-checks.md`, and you tell it in the conversation.
3. Write `people/limits.json`, and the first keywords in `people/settings.json` ([data-files.md](data-files.md)).
4. Run `python scripts/phd_search.py render`. The person reads `results/profile.html` and corrects it. Ask about three things: is the order of the directions right, is each limit really so firm, and is there a word that somebody who looks over their shoulder should not read?
5. Take five new examples of real groups that they have not seen. Write down for each one how you think they will judge it, and then show them the groups. After their answers, show them what you had written. Where you were wrong, ask why, and correct the profile. Do it again if you were wrong more than once or twice.

**The decision:** is the profile right? Write it into `people/decisions.md`, with "Current step: 3. Professors". Commit, and go on with [find-professors.md](find-professors.md).
