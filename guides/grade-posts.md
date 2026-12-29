# Grade posts and research groups

**Aim:** a grade that this person would give too, if they had read everything you read. It says how well the research of a post fits one person's research interests.

## Before you start

1. Read `people/lessons.md` and `people/feedback.jsonl`: what this person said about earlier grades.
2. Read the person's profile (`people/settings.json` names it) and `people/limits.json`.
3. Look at earlier grades of similar posts in `data/posts/grades.json` and their notes, above all where the person changed a grade.

## 1. The scale

| Grade | Name | Meaning |
| --- | --- | --- |
| 0 | Out of scope | It is not a PhD post. |
| 1 | No fit | The research is outside the person's interests. It is not worth reading. |
| 2 | Weak fit | It shares some methods or words with their interests, but the research is mainly in a field they do not want. A last resort. |
| 3 | Possible fit | The topic is next to their interests. They could make a believable case and might enjoy it. Worth applying when few better posts are open. |
| 4 | Good fit | The topic is clearly inside their interests, but it is not their main question, or it is in an applied setting they would accept. Worth a full application. |
| 5 | Great fit | The question is at the centre of their interests. They would apply without hesitation. |
| call | No grade | The applicant writes the project, so the fit depends on what they propose. |

1. Grades 1 to 5 measure research fit alone. The city, the pay, the start date and other practical points do not change them. The life check covers those.
2. A PhD post is a paid doctoral position, or a funded doctoral call or admission round with a deadline. A post "for a PhD or a postdoc" counts. So does a programme that takes applications all year; it has no deadline.
3. Grade each post for one person. Judge it yourself from the advert and the profile, and not from the reason why the watch matched it.
4. For a "call", say in the note which professors the person could approach and how close their work is. Admission rounds, calls with fixed projects and open places in a named group get a normal grade.
5. Ask first what the student would do on a normal day. When that is a firm no for this person, the grade is at most 2, however beautiful the idea of the project is. The advert's list of duties and its required experience say more about this than its first paragraph.
6. A post outside the watched regions gets a normal grade too. That nobody has checked the life there is a complication.

## 2. The advisor and the group

**An advert is not enough for a good grade.** It shows what somebody wrote for applicants. What the student will really do depends on what the advisor and the group do. In our experience, grades that rested only on adverts were often wrong, in both directions.

1. Find out who would supervise, and in which group: from the advert, and otherwise from the contact person, the project page or the group page. Note how you know it: "advert", "inferred" or "unknown".
2. **Grade in two steps,** because a close look at every group costs too much.
   - First grade every post from its advert, with a short look at the group.
   - When the first grade is **2 or higher**, research what the advisor and the group really work on, and grade the post again. The final grade rests mainly on this. It can go up, stay or go down. Skip this for a 0 or 1, for calls, and for closed posts, unless the person asks.
3. The group research answers these questions, with links. Read abstracts, and do not guess from titles.
   - What are the main themes of the advisor's papers in the last five years?
   - What are the newest papers about, and which themes have stopped?
   - How much of the work is proofs, tools, applications, or experiments that explain why something works?
   - Who leads the theme that fits this person, and is that person still there?
   - Would this person enjoy the way this group works?
4. Save it in `data/posts/groups/<slug>.md`, one file for each group. The slug is the surname and the institution, such as `lovelace-examplia`. The first line is a heading with the name and the group. List the slug in `group_files` in the grade of every post of the group. Use a file that is less than six months old again, and look only for newer papers.
5. If the group is not in `data/professors/` yet and fits, add it there too.
6. When the advert gives no topic, grade from the group's work, with low confidence. Do not hold the grade down because the topic is missing.

## 3. Complications and confidence

1. A complication is an obvious practical point that could stop this person from taking the post: a start before they finish their degree, a required language they do not speak, a rule about nationality, a long commute, pay that leaves less than the limit, a post that does not clearly lead to a PhD, or a call where they must find a supervisor themselves. A closed post is not a complication, because the table shows it. Name each one in a few words in `problems` of the grade record, with the number when there is one: "Money: about 230 EUR left, your limit is 550". The table shows these words.
2. Ask the person when you are not sure whether something would stop them, and write the answer into `people/lessons.md`.
3. Confidence is high, medium or low. It is low when the advert is thin, the topic is not stated, or the fit depends on something you could not check.

## 4. The steps for one post

1. Read the whole advert, and save its text as `data/posts/adverts/<key>.txt` ([data-files.md](data-files.md) says what the key is).
2. Compare the start date and the deadline with the table. When the watch missed one or read it wrong, write the correction into the grade record.
3. Find the advisor and the group, and decide the first grade, the complications and the confidence.
4. With a 2 or higher, do the group research and grade again. When the grade changes, keep the first one in `history` with the reason.
   Look at the money before you tell somebody to hurry: a close deadline does not matter when the pay fails their limit.
5. When the advert's title is messy or does not say what the research is about, write a clearer one in `display_title`: "PhD position on <topic>", with the group or project in brackets when that helps. Base it only on the advert.
6. Write the note `data/posts/notes/<key>.md`: the post; the advisor and how you know them; the group research in one or two sentences with a link; the fit, with reference to the profile; the grade and the confidence under a heading "Grade"; the complications under a heading "Complications"; and a "History", newest last. The grade in the note must always be the current one.
7. Add the record to `data/posts/grades.json`, and run `python scripts/phd_search.py render` and the tests.

Do not grade a post again that has a grade, unless the person asks. Never change a grade that a person set.
