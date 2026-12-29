# Step 5: the daily watch

**Aim:** the table of posts fills by itself, with every fitting post at every university within reach of the watched regions.

The watch is a small program without AI. Once a day it reads the job sites, compares new adverts with the regions, the professors and the keywords, and writes the matching ones into the table. It does not grade. Grades come with a deep search.

## What to explain before you start it

- **The default:** it runs on GitHub, in the person's private copy, for a few minutes a day. It needs a GitHub account and nothing else. GitHub gives every account a number of free minutes for private repositories each month. Look up the current number, and compare.
- **An alternative:** it runs on the person's own computer, whenever they or a scheduled task start `python scripts/phd_search.py run`. Then nothing is on GitHub. Some sites show only the newest two weeks, so a run every few days is needed. `python scripts/phd_search.py status` says how long ago the last one was: remind the person when it is more than a week. This is also a good way to begin until the private copy is on GitHub. From then on, run it here only with `--dry-run`, so that the two do not get different tables.
- **When personal things must not go to GitHub:** a small copy runs there, and this repository stays on their computer (see below).
- **The drawback, said openly:** nobody is alerted. The table fills in the background, and a good post with a close deadline can pass unnoticed between two visits. Some calls are open for only ten days. If they want alerts, build them together, for every post or only for good ones. One way without another account: the workflow opens an issue for each good post (`gh issue create`), and GitHub sends it by e-mail.

## Set it up

**First find out how PhD places are given in each country.** In much of Europe they are job adverts, and the watch can read them. In the United States, Canada, Australia, parts of Asia and often in the United Kingdom, students apply to a programme once or twice a year. For such a region there is no job site to read. Write the rounds with their deadlines into `people/search-places.md`, add each one as a find of the kind "call" when its date is known ([search-for-posts.md](search-for-posts.md)), and tell the person when the next one closes. Many regions have both.

1. **Keywords.** In `people/settings.json`, give each person core words and support words ([data-files.md](data-files.md)). Take them from the profile and from real adverts. A core word should hardly ever appear in a post of another field. A keyword counts as a whole word, in the singular and the plural: "mobile robot" finds "mobile robots", and not "robotics". So write other forms and other languages as words of their own, such as "robotics" and "Robotik".
2. **Names.** For each watched region, check `cities`, and for each university `aliases` and `departments`, in every spelling that adverts use, also in the local language. A missing name loses posts. Every PhD post of a department in `departments` goes into the table. When such a name is broad, for example a whole faculty, write narrower ones into `every_post_from`, or an empty list. Then only professors and keywords count there.
3. **Readers.** Every university needs a reader for its job site. The table below says what the included ones cover. Name the right one in `readers`. When there is none, write it: [write-a-reader.md](write-a-reader.md). A reader that does not cover a university gives no posts and no error, so check that the university really comes up.
4. **Try it:** `python scripts/phd_search.py run --dry-run` reads everything and saves nothing. The first run takes long, because every advert is new. It says why each post matched, and which ones came close. Are there posts that do not belong there? Does a post that you know is open come up? Change the keywords until you are content, and show the person a few matches. `python scripts/phd_search.py run --dry-run --again` tries changed keywords on the same adverts within seconds, without asking the sites again.
5. **The decision:** start the watch?
6. **Start it.** On their own computer, `python scripts/phd_search.py run` reads the sites and writes the page; commit the result. On GitHub: copy `scripts/watch/daily-watch.yml` to `.github/workflows/daily-watch.yml`, commit, and push with the person's word. Then start it once by hand (`gh workflow run daily-watch.yml`) and wait until it is green. GitHub ties scheduled runs to the account whose commit last changed the times in that file, so the e-mail address of that commit must belong to a GitHub account.
7. Write the choice into `people/decisions.md`, with "Current step: 6. Deep search". Propose the first deep search soon, because the first posts have no grades yet.

## The small copy, when nothing personal may go to GitHub

`scripts/watch/small_copy.py` writes a second folder with its own Git repository. It holds the program, the names of the watched universities and professors, the keywords, and the public posts. It holds no interview, no profile, no limits, no money, no grades and no names of people who search.

1. Put words that must never leave this computer into `never_send` in `people/settings.json`.
2. `python scripts/watch/small_copy.py ../phd-watch` writes the folder, and prints the list of its files. Show the person this list before anything is sent.
3. The person makes an **empty private** repository on GitHub, for example `phd-watch`. Then `git -C ../phd-watch remote add origin <its address>`, and with their word the same command with `--push`. The commits name nobody. But GitHub starts the watch by itself only when the address of a commit belongs to an account, so ask the person for the address that ends in `users.noreply.github.com` (GitHub, Settings, Emails), and set it for this folder first: `git -C ../phd-watch config user.email <address>` and `user.name <login>`. The workflow is already in it. Start it once by hand, as in step 6 above.
4. Later, the same command fetches what the watch found, adds the finds of your deep searches, and writes the folder again. Run it at the start of a conversation about posts, and after every change of a region, a professor, a keyword or a reader. A change works on GitHub only after `--push`, which needs the person's word.
5. The table in the small copy is the master. So do not run `python scripts/phd_search.py run` here without `--dry-run`, because the IDs would differ.

## The readers that are included

| Reader | What it covers |
| --- | --- |
| `academictransfer_nl` | Netherlands: Maastricht, TU Delft, Leiden, University of Amsterdam, VU Amsterdam, TU Eindhoven and CWI. The site has all Dutch universities: add others under `ORGANISATIONS` |
| `nav_no` | Norway: all employers |
| `aalto_fi` | Finland: Aalto University |
| `liu_se` | Sweden: Linköping University |
| `varbi_se` | Sweden: Uppsala University, KTH and Stockholm University, which use the system Varbi. Others with an address `<code>.varbi.com` can be added under `SITES`. Karolinska Institutet lists its PhD posts on a page of its own |
| `dtu_dk`, `ku_dk`, `itu_dk` | Denmark: DTU, University of Copenhagen, IT University of Copenhagen |
| `kuleuven_be`, `vub_be`, `uliege_be` | Belgium: KU Leuven, VUB, Liège (only titles, because its adverts are PDF files) |
| `univie_at`, `wu_at`, `jku_at`, `tuwien_at` | Austria: University of Vienna, WU Vienna, JKU Linz, TU Wien. The Medical University of Vienna has no reader, because its adverts are PDF files |
| `epfl_ch` | Switzerland: EPFL |
| `uni_goettingen_de` | Germany: University of Göttingen, and a few posts of its Max Planck neighbours. German titles rarely say "PhD", so its reader decides from the text. A good example for other German universities |
| `uv_es` | Spain: University of Valencia, the calls for PhD contracts of its research projects |
| `euraxess` | A European job board. It reads the last 14 days in the countries of the watched regions that name it. It knows 14 countries; add others under `COUNTRIES`. In 2026 the site ignored the filters when GitHub's servers asked, so test it there |

## How it works

1. **Watch list.** The regions with the status "watched", their universities and cities, the professors there with a fit of 3 or better, and the keywords of each person. When a region, a professor or a keyword changes, the next run reads the open adverts again.
2. **Matching.** A post goes into a person's table when it names one of those professors, when it is in a department that fits, or when its text holds enough keywords (`scripts/watch/matching.py`).
3. **Same post twice.** The same advert on two sites becomes one row. Two links belong to one post when they have the same site and the same number of the post, also when the language or the end of the link differs (`url_key` in `scripts/watch/posts.py`).
4. **Deadlines.** When the list of a site shows that a deadline moved, the table follows. Some sites show no dates in their list. So check the live advert before you tell a person that a post is closed.
5. **Limits of time.** A site gets at most 10 minutes for each run, and all together 40. What is left is read the next day. So the first days can bring posts little by little.
6. **Problems.** A site that cannot be read never stops the others. It is named by `python scripts/phd_search.py status`, on the page, and in `data/watch/runs.jsonl`.

## When something is wrong

1. `python scripts/phd_search.py status` names the job sites with a problem. `gh run list --workflow daily-watch.yml` shows the runs.
2. A site that lists nothing or reports an error usually changed its page. Repair its reader ([write-a-reader.md](write-a-reader.md)). An error such as "network is unreachable" is often gone the next day.
3. If the scheduled runs do not start at all, start one by hand. When that works, commit the lines with the times again from an account that GitHub knows.
4. Some sites answer GitHub's servers differently than a home computer. Test there too.
5. If `results/posts.html` or `data/posts/INDEX.md` conflict in a merge, take either side and run `python scripts/phd_search.py render`.
6. If `data/watch/` conflicts, take the version from GitHub for the whole folder: `git checkout origin/main -- data/watch`. Then run `python scripts/phd_search.py add-finds`. Your finds stay in `data/posts/search-finds.json`, so nothing is lost. A find can get another number then, and its grade, note and mark follow it. Tell the person when a number changed. Never mix two versions of these files.

If a region is not watched any more, set its status to "dropped". Its posts stay in the table.
