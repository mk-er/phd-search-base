# Step 6: the deep search

**Aim:** every open post in the watched regions has a grade that the person can trust, and no good post is missing. The person starts a deep search whenever they like. Suggest one when many posts have no grade, or when the last one is a few weeks old.

Explain before the first one: it takes you a while and uses up a part of what their AI plan allows, and at the end they see the grades and tell you where you were wrong.

## What to do

1. **Grade what the watch found.** `python scripts/phd_search.py list --not-graded` shows it. Follow [grade-posts.md](grade-posts.md), with the group research for everything that gets a 2 or more.
2. **Look for what the watch missed:**
   - the pages of the professors in `data/professors/` and their groups;
   - the calls and doctoral programmes of the universities, which often are not on a job site. In countries where students apply to a programme, this is the main way in;
   - job boards and the web, with the person's topics and each watched city;
   - `people/search-places.md`, if it exists. Make it when you find pages that are worth reading each time, and add the dates of calls that come every year.
3. **Compare.** `python scripts/phd_search.py show <link>` says whether the table has a post already. Also look for its title and its employer, because the same post can have several links.
4. **Add every new post** to `data/posts/search-finds.json` with a grade, whatever the grade is, because the person can correct only what they see. A post that is clearly in another field from its title alone needs no grade; list it in `data/posts/skipped/<date>.jsonl`. Then pull once more, so that you have the newest table, and run `python scripts/phd_search.py add-finds`. When `data/watch/` conflicts later, see the end of [daily-watch.md](daily-watch.md).
5. **Ask why the watch missed it** (`miss_code`). When several posts have the same reason, repair it: a missing keyword, a missing department, a missing reader.
6. **Write an entry** in `data/posts/search-runs.md`: the date, what you covered, how many posts you graded, what you found, and what you did not finish.
7. Run the tests, and commit.

With many posts, use helpers ([work-with-helpers.md](work-with-helpers.md)), for example one for each region. Afterwards compare their grades: similar posts should have similar grades.

## What to tell the person

1. The good posts first (4 and 5), each with one sentence on what the student would do, why it fits, and what speaks against it. Then those that close within two weeks.
2. What surprised you, and which grades you were least sure about. Ask about those.
3. They open `results/posts.html`. Their remarks are worth more than anything else here: [handle-feedback.md](handle-feedback.md).

Check the live advert before you say that a good post closes soon or is closed. Employers extend deadlines.

## When the person sends one post or one page

Do only this, and no whole search: check with `show <link>` whether it is there, grade what is missing, add it as a find, and tell them. If the page will list new posts again, add it to `people/search-places.md`.

## Why the watch missed a post

| Code | Meaning |
| --- | --- |
| M1 | The watch does not read this site. |
| M2 | It reads the site, but its reader did not list the post. |
| M3 | The listing named no watched university or city. |
| M4 | The post did not read like a PhD post. |
| M5 | It read the post, but neither a professor, a department nor the keywords matched. |
| M6 | It has the post only for the other person. |
| M7 | It is no job advert, such as a call or a sentence on a group's page. |
| M8 | Unknown. |
