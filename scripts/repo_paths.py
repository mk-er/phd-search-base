"""Every place in the repository that the code reads or writes, in one list.

Each value is relative to the root of the repository, so the tests can use it with another folder:
    root / repo_paths.GRADES
guides/data-files.md describes the files.
"""
# The people who search, and what they want
SETTINGS = "people/settings.json"
LIMITS = "people/limits.json"
DECISIONS = "people/decisions.md"
LESSONS = "people/lessons.md"
FEEDBACK = "people/feedback.jsonl"

# What agents find and judge
PROFESSORS = "data/professors"
REGIONS = "data/regions"
POSTS = "data/posts"                 # INDEX.md, grades.json, search-finds.json, marks.json, notes/, adverts/, groups/
WATCH = "data/watch"                 # register.json, state.json, runs.jsonl: only the watch writes here

# What people open
RESULTS = "results"
PROFILE_PAGE = "results/profile.html"
REGIONS_PAGE = "results/regions.html"
LIFE_PAGE = "results/life.html"
POSTS_PAGE = "results/posts.html"

# Working folders of helper agents, ignored by Git
HELPERS = "agent_temp_folders"
