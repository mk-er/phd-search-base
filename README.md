# phd-search-base

A base for finding a PhD that fits you, in a place where you can live well, together with an AI agent such as Claude Code or Codex.

You talk with your agent. It learns who you are and what you want to work on, finds professors who fit, checks what life would be like there, and watches those places for open positions. You decide at every step.

This is a starting point and not a finished product. It has a good default for everything, and you change what you like by asking your agent.

## What you need

- An account for a strong AI agent that works with files on your computer, such as Claude Code or Codex. The agent does a lot of reading for you, so a large plan helps.
- Git, and Python 3.12 or newer.
- A GitHub account, if you want the daily watch to run by itself.

## Begin

1. Click **Use this template**, then **Create a new repository**, and choose **Private**. It will hold your CV, your limits and your money. Please do not fork it, because a fork of a public repository is public. If you do not want personal things on GitHub at all, your agent will show you how to keep them on your computer.
2. Clone your copy, and open the folder with your agent.
3. Say **"start"**.

Have your CV at hand, and your papers, thesis or transcript if you have them. The interview is the most important part. Take your time for it; you can stop and continue on another day.

## What happens

| Step | What you do |
| --- | --- |
| 1. Start | Say who is searching and who moves with you, and give your documents |
| 2. Interview | Talk about what you enjoy, how you like to work and how you want to live. Then correct your profile |
| 3. Professors | Pick the regions that interest you, from a short list with the best groups in each |
| 4. Life check | Compare pay, homes, costs and commutes, and choose the regions to watch |
| 5. Daily watch | A small program collects new posts in those regions every day |
| 6. Deep search | Whenever you ask, the agent grades the new posts and looks for more. Tell it where it is wrong, and it gets better |

You only need to open the pages in `results/`. Everything else is for your agent.

## What you can ask later

- "What does the advisor of A-021 work on?"
- "A-021 should be 2, it is mostly robotics."
- "Which good posts close in the next three weeks?"
- "I could live with less money. What comes back?"
- "Do a deep search."
- "I don't like this page. Make it simpler."

## Good to know

- Nothing alerts you. If you want alerts, ask your agent to build them.
- The agent can be wrong. Check a deadline, a salary or a visa rule yourself before you rely on it. Every fact has its source.
- The daily watch reads public job sites, politely and once a day. Readers for about 20 sites in Europe are included, and your agent writes the ones that you need.

Agents start with [AGENTS.md](AGENTS.md). The licence is [MIT](LICENSE). It does not cover the saved job adverts in `tests/fixtures/`: these belong to their publishers and are there only for the tests.
