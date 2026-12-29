# Step 4: the life check

**Aim:** for each chosen region, the person can see what a life there would really be like: what is left at the end of the month, how they would live and travel, and what they would gain or miss. Then they choose which regions to watch.

## For each region

Fill in `data/regions/<id>.json` ([data-files.md](data-files.md)). Use the sources of the country itself, with the date and the link.

1. **Every university within reach.** Not only the one that led you here: all universities and research institutes with PhD places in a fitting field, from which the person could live in this region. A post can open at any of them. **Write one entry for each place of work.** Many institutes have two sites, and the second one can be 100 km away.
2. **How somebody gets a position there:** job adverts, a yearly call, a scholarship, an admission round. Who may apply? Some programmes ask for residence in the region, a certain nationality, or a degree that is not older than some years. When is the call, and for how many days is it open? One rule here can change the picture of the best region.
3. **The pay at each of them.** It depends on the university, the contract and sometimes on the funder. The same city can work with one university's pay and fail with another's. Find the salary table or the scholarship, and calculate what arrives after tax and contributions in a normal month. Most countries have an official or well-known calculator for the net pay; name it as the source. Payments that come once a year, such as holiday pay, are kept apart (`once_a_year`). Look for fees that a doctoral candidate has to pay.
4. **A realistic home.** Look at what is really for rent now, in a place from which the commute works, for the number of people who move. Say what it costs with everything included. An average rent from a statistic is often far from what a newcomer finds. A home **fits** only when you know that it does, with everything that must hold for this person, for example that the dog is allowed. Otherwise it is unknown. Many rental sites refuse to be read by a program. Then look at the housing office of the university, at smaller local sites, or ask the person to open a link and tell you what they see.
5. **The other costs:** food, transport, insurance, electricity, internet, phones, clothes, trips home. Many countries publish a reference budget.
6. **The move:** what has to be paid once, such as the deposit, visas, flights, furniture and a second rent in the first month. Compare it with what they have saved. In many places it is more than people expect.
7. **The commute,** from door to door, at the times when people travel. Name the place you started from.
8. **The permit:** may this person live and work there, and may those who come along? What does it cost, and how long does it take?
9. **The topics that matter to this person** (`topics` in `people/limits.json`), each with a verdict and a reason. Compare with the limit as it is: a walk of 17 minutes does not hold a limit of 15, even when it is close. Say so, and let them decide. Do not add topics that they do not care about. Do tell them when you find something important that nobody thought of.

Leave a number empty when you do not find it, and name it under `unknown`. An unknown never counts as a pass. When a new number contradicts something that you said earlier, say so in the same message. People remember the first number.

This too is good work for helpers, for example one for each region. Compare their results at the end: two helpers can judge the same thing differently.

## Money

The scripts calculate what is left from the saved numbers and the limits. A region that fails because of money **stays on the page with its numbers**. People change their standards when they see the results, and that is what this page is for. When they do, change the limit in `people/limits.json` and run `python scripts/phd_search.py render`. Nothing needs to be researched again.

A new limit makes people ask "what comes back?", also about regions that never had a life check. Then make a quick guess for each of them, with `rough: true` ([data-files.md](data-files.md)). A guess never looks exact, and it never says that a region passes or fails.

## The decision

1. The person opens `results/life.html`. Say in a few sentences what you would choose, what each region is best at, and what is still uncertain. With two people who search, say for each region what is left while only the first one has a position. **Say first what could spoil a region,** and do not leave it to a line at the bottom of the page. Explain the short names of institutes.
2. They choose the regions to watch. Set these to "watched". Set the others to "dropped" only when the person is sure; otherwise leave them "chosen".
   Say honestly whether these are enough. How many fitting groups are there for each person, and how many posts a year is that? Two people need two posts at nearly the same time. Agree on a day when you count the posts, and on the region that comes next if they are too few.
3. Write the choice into `people/decisions.md`, with their reasons and "Current step: 5. Daily watch". Commit, and go on with [daily-watch.md](daily-watch.md).
