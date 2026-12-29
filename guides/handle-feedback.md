# Handle a remark about a grade or a post

**Aim:** the grade is what the person says, and the next hundred grades are better because of it. This is how the search learns. Without it, the grades stay a stranger's guess.

A remark can be a grade ("A-021 should be 2"), an opinion ("this sounds fun"), or something general ("I am tired of medical topics"). It can come at any moment of a conversation.

1. Run `python scripts/phd_search.py show <ID>`. It prints the grade, the note, the group findings and earlier remarks.
2. Add a line to `people/feedback.jsonl` ([data-files.md](data-files.md)), with their own words as closely as you can.
3. **If they gave a grade, it becomes the grade.** In `data/posts/grades.json`, set `graded_by` to the person and `graded_on` to today, write their reason in `reason`, and move the old grade to `history` with "<name>'s feedback". If they gave only an opinion, ask whether they want another grade.
4. **Find out why you were wrong.** Read the note, the advert and the profile again. Choose the cause, and ask when it is unclear:
   - "document": the profile is wrong, incomplete or unclear;
   - "missed": the profile said it, and you did not use it;
   - "judgement": the profile was clear, and you weighed things differently;
   - "new": they changed their mind, or know something that is not in the documents.
5. **Write or update a lesson** in `people/lessons.md`: a short instruction for later grades, with an ID, the date and an example. A good lesson says what to do, such as "Base the grade on what the group does. When a post names the group and gives no topic, do not hold the grade down for that."
6. If the cause is "document" or "new", propose the exact change to the profile, and make it when they agree.
7. Look for other posts that the lesson affects. List the grades you would change, and ask before you change them. Never change a grade that a person set.
8. In the post's note, write the new grade under "Grade" and the remark under "History". Run `python scripts/phd_search.py render` and the tests, and commit.

A remark can also be about a professor, a region or a page. Then change that record or page, and ask yourself whether the profile or the limits need the same correction.
