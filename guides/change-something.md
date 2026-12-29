# Change something here

This repository is a base. It is meant to be changed until it fits the person who uses it: their taste, their field, their way of working. You and the person may change, replace or remove everything in it, including this guide.

## How

1. Understand what they want to be different, and why. "The page is confusing" can mean ten things. Ask, or show two versions.
2. Say what the change needs and what it could break, in one or two sentences. Do it when they agree.
3. Change the thing itself, and everything that speaks about it: the guide, the data format, the test.
4. Run `python scripts/phd_search.py render`, look at the page yourself, and run the tests.
5. When it is a decision that later agents should know, add it to `people/decisions.md`. Commit.

A test that fails after a wanted change is not an obstacle. It shows what else depended on the old way. Change the test when the new way is right.

## Where things are

| They want to change | Look at |
| --- | --- |
| How a page looks, its colours or columns | `scripts/pages/` (profile, regions, life check; `style.py` holds the shared look), `scripts/watch/table.py` (posts) |
| What counts as enough money, or another limit | `people/limits.json`; the calculation is `scripts/pages/money.py` |
| The grade scale, or how deep a group is researched | `guides/grade-posts.md` |
| The questions, or the way you interview | `guides/interview.md` |
| When you stop and ask | `AGENTS.md`, "How decisions are made" |
| Which posts the watch catches | keywords in `people/settings.json`; the rules are in `scripts/watch/matching.py` |
| The language of the pages | the texts in `scripts/pages/` and `scripts/watch/table.py`; the dates in `scripts/watch/common.py` (`show_date`, `show_start`) |
| The language of your conversation | nothing; speak the person's language |

## Ideas that others may want

These are not built in. Build them with the person when they ask:

- an alert for new posts or close deadlines, by e-mail, phone or chat;
- grades that come by themselves on a schedule, if their agent can run on one;
- help with the application itself: letters, a CV for each post, a list of what was sent (`people/<key>/applications/` is a good place);
- a map of the regions, or a comparison of two posts side by side;
- another kind of position, such as a postdoc or a job in industry.
