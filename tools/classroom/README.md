# The Google Classroom for new students

`Code.gs` fills a Google Classroom class with **Robotics 1** (9th and 10th grade): 16 units, each with a
reading list of short lessons, a self-grading practice quiz (two when it would have over 20 questions), and a
question or two to answer at the shop.

The lessons open on the team's site, so an edited lesson is current everywhere at once. The quizzes come from
`tools/slothtune/course/robotics1/`. No password, key or token is stored anywhere: the script runs in Google
Apps Script, signed in as the teacher who opens it.

## Set it up (about 10 minutes, once)

1. Open [script.google.com](https://script.google.com) with your @rawrobotics.org account: **New project**. Name it
   `Classroom builder`. (The script refuses any other account.)
2. Replace everything in `Code.gs` with this folder's `Code.gs`.
3. **Project Settings** (the gear): tick **Show "appsscript.json" manifest file in editor**. Back in the editor,
   replace everything in `appsscript.json` with this folder's file. Save.
4. Pick **check** in the toolbar and press **Run**. Google asks for permission the first time; because it is your
   own script it says the app isn't verified: **Advanced**, then **Go to Classroom builder**. The log then lists
   what would be made. Nothing has changed yet.
5. Pick **build** and press **Run**. It makes the class `Robotics 1` if there isn't one, with nobody in it, and
   fills Unit 1 only, all as drafts. If Google says the account can't make a class, turn Classroom on for it in
   [admin.google.com](https://admin.google.com), under **Apps**.

## Look at Unit 1 before the rest

These depend on Google and on your account's settings, and can only be seen on a real class:

- [ ] A lesson link opens on a student's Chromebook, on the school's network.
- [ ] The quiz opens for a **student** account, not only yours. If it says they need permission: open the form,
      **Publish** (or the published options), and let anyone with the link respond.
- [ ] After sending it, the student sees the score and the reason for each answer. If not: in the form's
      **Settings**, **Release grade**, choose **Immediately after each submission**.
- [ ] The quiz assignment says **Ungraded**, and the student can take the quiz a second time.

Then set `units: 16` near the top of `Code.gs`, save, and run **build** again. If it says it stopped before the
time limit, run it again until it says **Done**. Post each unit when the team is ready for it.

## The quizzes are practice

A student sees a score and the reason for each answer in the form, and can take it again. Nothing goes into
Classroom's gradebook. To see how the team did, open the form and look at **Responses**: it shows each student's
scores and the questions most people missed.

If you ever want a quiz to count, Google can import the grades only when all of these are true
([its rules](https://support.google.com/edu/classroom/answer/9095575)): the form is attached with Classroom's own
**Google Forms** button and not as a link, it is the only attachment, it takes one response per student, and the
students are in the same domain as the teacher.

## Later

- **Lessons or quizzes changed?** Run **build** again: it updates what changed and makes no second copies. A quiz
  a student has already answered is left as it is, and the log says so.
- **Deleted something by hand and want it back?** Add `function again() { forget('u03', 'read'); }` (or `'quiz'`,
  `'form'`, `'tasks'`), run it, then run **build**.
- **A new class next year?** Make a fresh copy of the script: one script fills one class.
