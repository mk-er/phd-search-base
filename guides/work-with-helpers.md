# Work with helper agents

Large steps go faster when several agents work at the same time: finding professors, checking regions, grading many posts. The agent that talks with the person is the coordinator. It gives each helper one folder, and later moves the useful results from there into the repository. A helper reads whatever it needs in the repository, and writes only in its own folder.

Before you start helpers for the first time, tell the person how many you would use and what for, because helpers use their account. Follow their wish about the number and the model, and write it into `people/decisions.md`. A good default is at most five at the same time.

## The folder of a helper

`agent_temp_folders/<task>/<helper>/`, such as `agent_temp_folders/deep-search-2027-01-11/S1/`. Git ignores these folders.

| File | Who writes it | What it holds |
| --- | --- | --- |
| `instructions.md` | The coordinator, before the helper starts | The goal, the exact scope, the guide to follow, what is already known, the form of the output, and when to stop |
| `progress.md` | The helper, after every finished item | What is done, what is left, and how to continue |
| `output/` | The helper, after every finished item | The results: data files, or drafts of files for the repository |
| `scratch/` | The helper | Downloads and small scripts |

`agent_temp_folders/<task>/STATUS.md` belongs to the coordinator. It says which helper does what and what is already merged, so that another conversation can take over.

## For the coordinator

1. Look for unfinished work first. If there is already a folder for this task, read its `STATUS.md` and continue it.
2. Split the work so that no two helpers write about the same thing.
3. Write `instructions.md` so completely that the helper needs nothing from the conversation. Explain the aim, and let it find the way. Start it with a short prompt: its name, its folder, and "read instructions.md and do what it says; if the folder already has progress, continue from it".
4. When a helper finishes, read its output before you use it. Check a few facts and links yourself. Compare the helpers with each other, because two of them can judge the same thing differently.
5. Move what is needed to its place in the repository. Nothing goes there unread.
6. Run `python scripts/phd_search.py render` and the tests, and commit. Write in `STATUS.md` what is merged.
7. When everything is merged and the person has the report, delete the task's folder. Look inside first, and keep it if something in it is not saved elsewhere.

## For a helper

1. Read your `instructions.md`, then `progress.md` if it exists. Continue from there.
2. Write only in your own folder. Do not commit, and do not start helpers of your own.
3. Save after every finished item. You can be stopped at any time, and only saved work survives.
4. Mark every fact that you inferred, and list what you could not check.
5. Never put personal details of the person into a search or a form.
6. Give your summary in your final message. Some tools do not let a helper write a report file.
