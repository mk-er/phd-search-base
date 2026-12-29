# Step 1: start

**Aim:** you know who is searching, you have their documents, and they know what is going to happen. Keep it short. Everything else is explained when it is due.

Begin with a short welcome and with points 1 and 2 of the first conversation below. Then settle where personal things may lie, before you save any of them.

## Before anything personal is saved

This copy will hold a CV, limits, money and the whole interview, which often touches health and family. A private repository on GitHub is not public, but it lies on a company's computers. The same is true of everything that they show you: it goes to the company that runs you, as in every conversation with an AI. Say that in a few sentences now, and not only when the watch is set up. Then the person chooses:

1. **The private copy goes to GitHub (the default).** It is a backup, it works from several computers, and the daily watch can run there.
2. **Everything personal stays on this computer.** Then never push this repository; removing its remote (`git remote remove origin`) makes sure of that. The person needs a backup of their own. The daily watch can still run on GitHub, with a small copy that holds nothing personal ([daily-watch.md](daily-watch.md)).

Write the choice into `people/decisions.md`. For the first choice, check that the copy really is private:

- `gh repo view --json visibility` says "PRIVATE". If it finds no remote, nothing is on GitHub yet. If `gh` is missing or not logged in, ask the person to look at the repository's page: it says "Private" or "Public" next to the name.
- If it is public, stop and explain it. They change it on GitHub under Settings, General, Danger Zone, "Change visibility".

## The first conversation

One question in each message. The first conversation has several small ones, and together they feel like a form.

1. Say in a few sentences what you will do together: you learn who they are, find professors who fit, check the life there, and watch the good regions. They decide after each of these. You can stop at any point and continue on another day.
2. Ask **who is searching and who moves with them**, animals included. There are three cases:
   - one person alone;
   - one person who searches, with a partner or family who comes along;
   - two or more people who all search. Then each one goes through the interview, gets their own profile and grades, and a region has to work for all of them.
3. Ask for **what they have**: a CV, papers, a thesis, a transcript, a GitHub account, a homepage. More is better, and nothing is required. Save the files in `people/<key>/documents/`, or leave them where they are and note the place, as they like.
4. Read everything before you go on. Note what you would like to ask about.
5. Explain the **two interviews**, and let them choose. Say which one you would suggest after reading their documents, and why.
   - **Exploratory, then fine.** For someone who may want something new, or is not sure. It starts broad, with their past work and with examples of real research, and ends with the fine questions.
   - **Only fine.** For someone who wants to continue what they did so far. It confirms the topic and goes into how they like to work.

## At the end

- `people/settings.json` has everyone who searches, with a key and an `id_prefix`, and `others` for those who come along ([data-files.md](data-files.md)). The keywords come later.
- `people/decisions.md` has the first choices, and says "Current step: 2. Interview".
- Set up Python and run the tests once, so that you know the repository works on this computer.
- Commit. Then go on with [interview.md](interview.md).
