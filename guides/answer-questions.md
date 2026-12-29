# Answer a question

**About one post, professor, group or university:** run `python scripts/phd_search.py show <query>`. The query is an ID such as `A-021`, a link, or a part of a name, a title, a university or a city. It prints everything that is saved: the grade with its history, the reasons, the group findings, the professor and earlier remarks.

**About many posts:** run `python scripts/phd_search.py list`, for example with `--person ada --min-grade 3 --closes-within 21`. Every option can be left out. Grades 4 and 5 are good, and 3 is possible, so say which ones you mean.

**About a region, money or life:** read `data/regions/<id>.json` and `people/limits.json`. The calculation is on `results/life.html`.

**About the search itself:** run `python scripts/phd_search.py status`, and read `people/decisions.md`.

## Good habits

1. Answer the question first. Then say what is inferred, what is unknown, and when it was checked.
2. Before you say that a post closes soon or is closed, open its link and check the deadline. When it moved, write the new date in `deadline` and today in `deadline_checked` in `data/posts/grades.json`. A post without a grade may have a record with only `person` and such corrections.
3. If the answer is not saved, say so and offer to find it. Save what you find in its place, so that the next question can be answered from the files.
4. When a question shows that something important is missing in the profile or in the limits, propose to add it.
