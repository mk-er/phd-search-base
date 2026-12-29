# Step 3: professors and their regions

**Aim:** a short list of regions, each with groups whose research this person would enjoy. The person picks the regions that deserve a closer look.

Professors come first, and posts come later. Whether a post is open today says little, because it depends on the time of the year. A good group shows you a region that is worth watching.

## Where to look

Everywhere except where the person ruled it out (`excluded_countries` in `people/limits.json`). This is a **light** search: wide, and not deep. For each group, read what it works on and a few abstracts. The deep look at a group comes later, with a promising post.

1. Turn the profile into search terms. Use the words of the field, and also the words for the way of working.
2. Find people through their recent work. Good places: OpenAlex (`https://api.openalex.org`), Semantic Scholar, DBLP for computer science, arXiv, the programmes of the conferences in the profile, and the reference lists of papers the person liked.
   OpenAlex has a small daily budget for everybody behind the same internet connection. Searches are expensive, and lists filtered by the ID of an author or an institution are cheap. Its answers may tell you to register with an e-mail address; do that only if the person wants to. When one source refuses, use another, for example Crossref (`https://api.crossref.org`).
3. Go from the papers to the authors who lead the work, then to their group's page. Check that they are still there.
4. When you find a good group, look at its neighbours: other groups in the same city that fit.
5. Count what you have covered by country and by topic, and look where nothing came up. A gap may be real, or you may have used the wrong words.

This is good work for helper agents ([work-with-helpers.md](work-with-helpers.md)): for example one for each direction in the profile, or one for each part of the world.

Keep a log in `data/professors/search-log.md`: what you searched and where, what came up, and whom you left out and why. Without it, the next search starts from zero and shows the same wrong people again.

## What to save

One file for each professor in `data/professors/`, and one for each region in `data/regions/` with the status "found" ([data-files.md](data-files.md)).

- **Fit:** the grade scale of [grade-posts.md](grade-posts.md), judged by what the group really does. A professor with a 3 or better goes on the list.
- **Facts that this person cares about:** the size of the group, whether the professor still works on the thing itself, how often PhD students finish. Put them into `facts`.
- **Accepts students:** this is not a hard rule. Look at the group's page for a sentence about open places. Often you cannot tell. Then write "unknown" and **keep the professor**. Leave somebody out only when it is clear, for example after retirement or a move.
- **Region:** the place where the person would live, with everything that can be reached from it. Two universities in neighbouring cities can share one region.
- With two people who search, a region is good only when it has somebody for each of them.

## The decision

1. Run `python scripts/phd_search.py render`. The person opens `results/regions.html`. It works best with about 10 to 15 regions, each with its three to five best groups. The rest stays in the data.
   When they have a firm limit for money, look up one rough number for each region first: what a doctoral salary leaves there after tax, and what a home costs (`money_hint`). A region that can hardly work should not come as a surprise in the next step.
2. Tell them in a few sentences what surprised you, which regions you would pick, and where you were unsure. The page sorts by grade only. When your own order is another one, say why.
   Explain also that most groups say nothing about open places, and that this is normal.
3. They pick the regions that get the life check. Set these to "chosen" and the others to "not chosen". Nothing is deleted, and they can come back to it.
   When two people disagree, do not choose for them. Ask what could rule out each of the two places, look up only that, and tell them the answer. Often the disagreement is gone.
4. Their reactions tell you more about them. When they say no to a group you graded high, ask why, and correct the profile.

Write the choice into `people/decisions.md`, with "Current step: 4. Life check". Commit, and go on with [life-check.md](life-check.md).
