# The data files

Agents write these files, and the scripts read them. All of them are UTF-8. The tests check their form (`python -m pytest -q -n auto tests`). The examples are about an invented person.

You may add fields of your own. The scripts ignore what they do not know. When you change what a field means, change the script, the test and this guide with it.

| File | What it holds | Written in step |
| --- | --- | --- |
| `people/settings.json` | Who is searching, and the words the watch looks for | 1, 5 |
| `people/decisions.md` | Every choice the person approved, and the step the search is at | all |
| `people/<key>/interview.md`, `profile.md` | The answers, and the profile written from them | 2 |
| `people/together.md` | Only for people who move together: what a place must have for all of them. The profile page shows it at the top | 2 |
| `people/limits.json` | Limits and wishes in numbers and topics | 2 |
| `people/<key>/private-checks.md` | Only when needed: what you found about a private wish. It never goes to a page | 4 |
| `people/search-places.md` | Pages that are worth reading in each search, rounds with their deadlines, and universities that the watch cannot read | 3 to 6 |
| `people/lessons.md`, `feedback.jsonl` | What we learned from the person's remarks about grades | 6 |
| `data/professors/<slug>.json` | One professor and the group | 3 |
| `data/professors/search-log.md` | What was searched, and who was left out and why | 3 |
| `data/regions/<id>.json` | One region with its universities, pay, homes, costs and commutes | 3, 4 |
| `data/posts/` | Grades, notes, adverts, group findings, finds of the deep searches | 6 |
| `data/watch/` | What the daily watch found. Only the watch writes here | 5 |

`<key>` is a short lower-case name for a person, such as `ada`.

## people/settings.json

```json
{
  "people": {
    "ada": {
      "name": "Ada",
      "id_prefix": "A",
      "profile": ["people/ada/profile.md"],
      "keywords": {
        "core": ["program synthesis", "proof assistant"],
        "support": ["compilers", "type theory"]
      }
    }
  },
  "others": [{"who": "partner", "works_there": "wants to", "note": "needs a work permit"}],
  "keyword_threshold": 4
}
```

- `people` holds everyone who searches for a PhD. `id_prefix` is one capital letter, different for each person. The posts of that person get IDs such as `A-001`.
- `others` holds the people who move along without searching. Leave it empty when there are none.
- Optional: `never_show` is a list of words that must not stand on any page, because they would give away something private, such as "child" or the name of an illness. "child" also finds "children". `render` prints a warning with "PRIVATE" when a page, a source link or the reason of a grade holds one.
- Optional: `never_send` is a list of words that must never leave this computer, such as the person's home town. `scripts/watch/small_copy.py` stops when it finds one.
- A **core** word counts 2 and a **support** word counts 1, and both count double in the title. A post in a watched region matches when its words reach `keyword_threshold` and at least one of them is a core word.

## people/limits.json

```json
{
  "excluded_countries": [{"country": "Atlantis", "code": "xa", "why": "too far from family"}],
  "money_left_per_month": {"amount": 300, "currency": "EUR", "counts": "normal month"},
  "commute_minutes": 45,
  "commute_minutes_by_mode": {"walking": 15},
  "commute_modes": ["public transport", "bicycle"],
  "earliest_start": "2027-09-01",
  "latest_start": "2028-02-01",
  "savings": {"amount": 5000, "currency": "EUR"},
  "topics": [
    {"id": "nature", "name": "Nature nearby", "kind": "wish", "note": "climbing, at least once a week"},
    {"id": "language", "name": "Daily life in English", "kind": "limit", "note": ""}
  ]
}
```

- `money_left_per_month` is what must be left after all costs, for everyone who lives together. Without it, the pay must at least cover the costs. `counts` says what the limit is about: "normal month" (the default) or "average", which includes the extra payments of a year. Ask the person which one they mean.
- `commute_by_person` is optional, for people with different limits, such as `{"bo": {"commute_minutes": 60, "commute_modes": ["car"]}}` when only Bo drives. What it does not name stays as for everybody. A university may have a `commute_by_person` too, with a whole way for each person, when they travel differently.
- `commute_minutes` is the longest way from door to door. `commute_minutes_by_mode` is optional and limits one way to travel. For `commute_modes` use "public transport", "bicycle", "walking" or "car".
- The `country` of an entry in `excluded_countries` may also be a sentence, such as `{"country": "everything outside Europe", "why": "..."}`. The scripts recognize only countries, so you keep to the rest yourself.
- `code` is the country's two letters, as at the beginning of a region's ID. With it, a country is recognized however it is written.
- `savings` is what the person can spend on the move. The page compares it with `once` in a region. `earliest_start` and `latest_start` are shown, and you compare them with each post.
- Numbers have no quotation marks. Something in the wrong form is left out with a warning.
- What stands here holds for everybody who searches. A limit that only one person has goes into `commute_by_person`, or into a topic that names the person.
- A **limit** must hold. A **wish** makes a region better or worse and rules nothing out.
- `null` means that the person set no limit.

When a limit changes, change it here and run `python scripts/phd_search.py render`. The pages are calculated again from the saved numbers, and regions that failed can pass again.

## data/professors/<slug>.json

The slug is the surname and the university, such as `lovelace-examplia`. Write one file for each professor, also when two lead a group together. `name` is the first name and the surname, without titles, because the watch looks for this name in the adverts.

```json
{
  "name": "Ada Lovelace",
  "group": "Programs and Proofs Lab",
  "university": "University of Examplia",
  "region": "xx-examplia",
  "fit": {"ada": {"grade": 4, "why": "One or two sentences about the research and this person."}},
  "accepts_students": "unknown",
  "accepts_evidence": "The group page says nothing about open places.",
  "themes": ["proof assistants", "program synthesis"],
  "links": [{"title": "Group page", "url": "https://example.org/lab"}],
  "depth": "light",
  "checked": "2027-01-10"
}
```

- `fit` has one entry for each person that the professor could fit. The grades are those of `guides/grade-posts.md`, from 1 to 5.
- When the person gives a professor another grade, add `graded_by` (their key), `graded_on` and `history` to that entry of `fit`, and a line in `people/feedback.jsonl` with the slug as its `key`. It is protected like the grade of a post.
- `facts` is optional: short sentences about what this person cares about, such as the size of the group or whether the professor still writes code. The page shows them below the grade.
- `accepts_students` is "yes", "no" or "unknown". Keep a professor when it is unknown. Say in `accepts_evidence` where you looked.
- `depth` is "light" after the first search and "deep" after the group research. The findings of a deep look are in `data/posts/groups/<slug>.md`.

## data/regions/<id>.json

A region is a place to live, with everything that can be reached from it. The ID is the country code and the main city, such as `xx-examplia`.

```json
{
  "name": "Examplia",
  "country": "Exampleland",
  "currency": "EUR",
  "status": "chosen",
  "why": "One or two sentences: what makes this region interesting for the person.",
  "money_hint": "A doctoral salary there is about 2,300 EUR after tax, and a small flat costs about 950 EUR.",
  "cities": ["Examplia", "Exempleville", "New Examplia"],
  "out_of_reach": ["Farport"],
  "universities": [
    {
      "name": "University of Examplia",
      "about": "The large public university of the city.",
      "aliases": ["University of Examplia", "UoE"],
      "cities": ["Examplia"],
      "departments": {"ada": ["Department of Computer Science"]},
      "readers": ["example_uni"],
      "pay": {"net_per_month": 2300, "once_a_year": 1800, "year": 2027, "duration_years": 4, "basis": "salary scale, single, no children", "certainty": "official", "sources": ["s1"]},
      "commute": {"minutes": 25, "mode": "tram", "parts": {"walking": 9, "public transport": 16}, "from": "Old Town", "sources": ["s2"]}
    }
  ],
  "homes": [
    {"what": "2 rooms, 48 m², Old Town", "cost_per_month": 950, "fits": true, "note": "listing of 10 January 2027", "sources": ["s3"]}
  ],
  "costs_per_month": [
    {"what": "Food", "amount": 350, "sources": ["s4"]},
    {"what": "Health insurance", "amount": 0, "note": "taken from the salary", "sources": ["s1"]}
  ],
  "once": [
    {"what": "Deposit, two months of rent", "amount": 1900, "sources": ["s3"]},
    {"what": "Flight and first nights", "amount": 400, "sources": []}
  ],
  "permit": {"possible": "yes", "text": "What the person and those who move along need.", "sources": ["s5"]},
  "topics": {"nature": {"verdict": "good", "text": "Rocks at 20 minutes by train.", "sources": ["s6"]}},
  "rates": {"EUR": 1},
  "unknown": ["Whether the second year is paid the same"],
  "sources": [{"id": "s1", "title": "Salary table 2027", "url": "https://example.org/pay", "read": "2027-01-10"}],
  "checked": "2027-01-10"
}
```

- `status` is the last decision about the region: "found" (step 3), "chosen" for the life check, "not chosen", "watched", or "dropped". For "not chosen" and "dropped", write the person's reason in `status_why`. The pages show it, so it holds nothing private. A region keeps its file whatever its status is. Whether it fails because of money is not a status: the scripts calculate that.
- `cities` are the places from which adverts count for this region. Write every name that an advert may use: the English one, the local one (Copenhagen and København, Geneva and Genève), and the suburbs. `out_of_reach` names other places of the same universities that are too far away. When an advert of a university of the region names a place that is in neither list, the watch keeps the post, and `python scripts/phd_search.py status` asks about the place until it is in one of the two lists.
- `universities` lists every university within reach, and not only the one that led to the region. `aliases` are other names that adverts use. `cities` of a university are the places of its campuses; they count as places of the region, unless `out_of_reach` names them. `departments` are the ones that fit a person. Name the group or the small department: a broad name such as "Faculty of Science" brings in everything that it advertises. When the life page needs the broad name, write the narrow ones into `every_post_from`, in the same form; for the watch, it replaces `departments`, and an empty list means none. An empty `departments` means that nobody has looked yet, and the university counts for everyone. Once it names somebody, a person who is missing from it cannot work there. `readers` names the files in `scripts/watch/sources/` that read its posts.
- `money_hint` is optional: one short sentence for the regions page, before the life check. The page marks it as a first guess.
- `"rough": true` is optional. It marks a region with only a quick first guess. The life page shows it in a table of its own and never judges it. Remove the field when the life check is done.
- `about` is optional: one short sentence that says what this employer is.
- `net_per_month` is what arrives in a **normal month** after tax and contributions, without extra payments. `once_a_year` is optional: all extra payments of a year together, after tax, such as holiday pay or a 13th salary. `certainty` is "official", "estimate" or "unknown". Leave the number `null` when you do not know it. Never fill in a guess as a fact.
- **An amount is in the region's `currency`, unless it names its own.** The pay, a home, a cost and an entry of `once` may have a `currency`, for example when a university lies across a border.
- `once` holds what the move costs one time: the deposit, visas, travel, furniture, fees. It does not change the monthly sum. An entry with `"comes_back": true` is shown and not compared with the savings. Use it for a deposit, when the person says that they can lay it out. Without `once`, the page says that the costs of the move are unknown.
- A home, a cost and an entry of `once` may have `"certainty": "estimate"`. An amount without a source counts as an estimate too. Then the page rounds the result and writes "about".
- `fits` of a home is `true`, `false` or `null`. `null` means that nobody knows yet, for example whether a dog is allowed. The first home with `true` is used for the calculation. When there is none, the first one with `null` is used, and the region cannot fully pass. Homes and costs are for everyone who lives together. `amount` never includes the home.
- `parts` of a commute is optional and says how many minutes are of which kind. It is needed when the person has a limit for one way to travel. `accepted` is optional too: a short sentence such as "I can work in the train, twice a week at home." With it, this one way passes although it is over the limit. Write it only when the person said so.
- `permit.possible` is "yes", "no" or "unknown".
- `verdict` is "good", "ok", "bad", "mixed" or "unknown", for this person. "mixed" is for findings that point both ways. For a limit, it counts as unknown until the person decides. Then write "ok" or "bad", and say in the text who decided it and why.
- `rates` says how much one unit of another currency is worth in the region's currency. It needs an entry for every currency in `people/limits.json`, and for every other currency in this region.

**How money is calculated.** Left in a normal month = the net pay, minus the home, minus the costs. The average adds one twelfth of `once_a_year`. `counts` says which of the two is compared with the limit. With two people who search, the pay of both is added, and each may work at a different university of the region. A combination counts only when the commute holds too. Where every limit holds, a university with a saved professor comes first, then the most money left, and an estimated pay counts five percent lower. The pay of someone in `others` never counts, because it is not certain.

## data/posts/

| File | What it holds |
| --- | --- |
| `grades.json` | The grade of every graded post |
| `search-finds.json` | Posts that a deep search found and the watch did not have |
| `marks.json` | Which posts the person applied to, or will not apply to |
| `notes/<key>.md` | The reasons for one grade |
| `adverts/<key>.txt` | The saved advert |
| `groups/<slug>.md` | What one group really works on |
| `skipped/<date>.jsonl` | Posts that a deep search skipped because of their title: one line each, `{"title": "...", "url": "...", "employer": "..."}` |
| `search-runs.md` | One entry for each deep search |
| `INDEX.md` | One row for each post with links to its files. `render` writes it |

A post's key is its table ID, such as `A-021`. A post that a deep search found keeps its search key, such as `S-2027-01-12-001`, as the name of its files, its grade and its mark, also after it gets a table ID, because its table ID can change when two versions of the table are put together. `python scripts/phd_search.py show <ID>` translates between the two.

### grades.json

```json
{
  "grades": {
    "A-021": {
      "person": "ada",
      "grade": 3,
      "supervisor": "Name Surname",
      "group": "Group or department",
      "supervisor_source": "advert",
      "complications": true,
      "problems": ["Starts on 1 March, before the degree is finished"],
      "confidence": "medium",
      "reason": "One sentence with the main reason for the grade.",
      "graded_on": "2027-01-12",
      "graded_by": "agent",
      "history": [{"grade": 4, "graded_on": "2027-01-10", "graded_by": "agent", "why_changed": "Group research on 2027-01-12."}]
    }
  }
}
```

- `grade` is a number from 0 to 5, or "call" for a call where the applicant writes the project. `supervisor` and `group` may be `null`. `supervisor_source` is "advert", "inferred" or "unknown". `graded_by` is "agent" or the key of a person. `history` holds the earlier grades, oldest first. `problems` names each complication in a few words, because the table shows them. Leave it out when `complications` is `false`.
- Optional: `display_title` is a clearer title. `group_checked` (a date) and `group_files` (a list of slugs) belong together and say that the group research was done.
- Optional corrections of what the watch read: `start_text` with `start_date` (the earliest date that the text allows, or `null`), and `deadline` (a date, or `null` when there is none) with `deadline_checked` (the day you looked at the live advert).

### search-finds.json

```json
{
  "finds": [
    {
      "key": "S-2027-01-12-001",
      "person": "ada",
      "title": "Advert title",
      "employer": "Employer as the advert gives it",
      "location": "City",
      "url": "https://example.org/post",
      "deadline": "2027-02-15",
      "regions": ["xx-examplia"],
      "kind": "job",
      "found_on": "2027-01-12",
      "miss_code": "M7",
      "miss_detail": "One sentence on why the watch missed it.",
      "advert_text": "data/posts/adverts/S-2027-01-12-001.txt"
    }
  ]
}
```

`deadline` is `null` when there is none. `kind` is "job" or "call". The codes are in `guides/search-for-posts.md`. Keys are never reused, and a find is never removed. `python scripts/phd_search.py add-finds` puts new finds into the table.

### marks.json

`python scripts/phd_search.py mark A-021 applied` writes it. The other values are `not_applying` and `open`.

## people/feedback.jsonl

One line for each remark about a grade:

```json
{"date": "2027-01-14", "given_by": "ada", "key": "A-021", "person": "ada", "agent_grade": 4, "given_grade": 2, "words": "The person's words, as close as possible.", "cause": "judgement", "cause_detail": "One or two sentences.", "lesson": "L-03", "document_change": null}
```

`key` is the table ID, the search key of a find (its table ID can change), or the slug of a professor. `person` says whose table or fit it is about. `given_grade` is `null` when the person gave only an opinion; then the post needs no grade. `cause` is "document", "missed", "judgement" or "new" (see `guides/handle-feedback.md`).

## data/watch/

`register.json` holds every matched post, `state.json` every advert already read, and `runs.jsonl` one line for each run with the errors of every site. In `register.json`, the posts are in the list `items`.
