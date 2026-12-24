/**
 * Fills a Google Classroom class from Sloth Tune's course (courses.json on this repo's main branch).
 *
 * Runs in Google Apps Script as the teacher who opens it: no key, token or password is stored anywhere.
 * README.md beside this file has the steps. Run, in order: check, then build (again, until it says Done).
 * If the class doesn't exist yet, build makes it, owned by that teacher and with no students in it.
 *
 * What it makes, for each unit: a topic, one reading item that links the unit's lessons, a practice quiz (a
 * self-grading Google Form, or two when it has over 20 questions) on an ungraded assignment, and a short-answer question for each task at the shop.
 *
 * What it promises:
 *  - Everything is made as a DRAFT. Students see nothing until the teacher posts it.
 *  - Running it again changes only what changed in the course, and never makes a second copy.
 *  - A quiz somebody has already answered is left exactly as it is.
 *  - It never deletes anything, and never touches an item it didn't make.
 */
const CONFIG = {
  source: 'https://raw.githubusercontent.com/Stuart1745/slothtune/main/tools/slothtune/courses.json',
  course: 'robotics1',
  className: 'Robotics 1',        // the class's exact name in Google Classroom
  section: '9th and 10th grade',
  domain: 'rawrobotics.org',      // the teacher's account must be here, so the class never lands in a personal one
  units: 1,                       // how many units to fill, from the first: look at 1, then make it 16
  pointsPerQuestion: 1,
  budgetMs: 4.5 * 60 * 1000,      // Apps Script stops a run at 6 minutes: stop cleanly before that
};

/** Reads everything and says what build() would do. Changes nothing. */
function check() {
  const course = readCourse_();
  console.log('Signed in as ' + rightAccount_());
  const room = findClass_();
  lessonsAreLive_(course);
  const plan = [];
  if (!room) plan.push('Make the class "' + CONFIG.className + '"');
  else if (room.courseState !== 'ACTIVE') plan.push('Turn on the class "' + CONFIG.className + '"');
  course.units.forEach((u, i) => plan.push(...unitPlan_(u, i, load_(u.id)).map(p => p.say)));
  if (room) console.log('Class: ' + room.name + '  ' + room.alternateLink);
  console.log(plan.length ? plan.join('\n') : 'Nothing to do: the class matches the course.');
  return plan;
}

/** Makes or updates the class. Safe to run again: it carries on where it stopped. */
function build() {
  const lock = LockService.getScriptLock();
  if (!lock.tryLock(1000)) throw new Error('Another run is still going. Wait for it to finish.');
  try {
    const started = Date.now();
    const course = readCourse_();
    rightAccount_();
    let room = findClass_();
    lessonsAreLive_(course);
    if (!room && course.units.some(u => load_(u.id).course)) {
      throw new Error('The class this script filled is gone or renamed. Name it "' + CONFIG.className + '" again, or use a fresh copy of the script.');
    }
    room = makeClass_(room);
    let did = 0;
    for (let i = 0; i < course.units.length; i++) {
      const u = course.units[i], state = load_(u.id);
      if (state.course && state.course !== room.id) {
        throw new Error('This script already filled another class. Use a fresh copy of the script for a second class.');
      }
      for (const step of unitPlan_(u, i, state)) {
        if (Date.now() - started > CONFIG.budgetMs) {
          console.log('Stopped before the time limit after ' + did + ' step(s). Run build again to carry on.');
          return { done: false, did };
        }
        state.course = room.id;
        step.run && step.run(room.id, state);
        save_(u.id, state);       // after every step: a run cut short never makes a second copy
        console.log(step.say);
        did += step.run ? 1 : 0;
      }
    }
    console.log('Done. ' + did + ' step(s). Everything new is a draft: open ' + room.alternateLink + ' , look, then post.');
    return { done: true, did };
  } finally {
    lock.releaseLock();
  }
}

// ---------------------------------------------------------------------------------------------- the plan

/** The steps one unit still needs, in order. A step with no run() only tells the teacher something. */
function unitPlan_(u, i, state) {
  const steps = [], n = 'Unit ' + (i + 1), topicName = n + ': ' + u.title;
  if (!state.topic) {
    steps.push({ say: 'Make topic "' + topicName + '"', run: (room, st) => {
      st.topic = Classroom.Courses.Topics.create({ name: topicName }, room).topicId;
    } });
  }

  const read = readItem_(u, n), readHash = hash_(read);
  if (!state.read) {
    steps.push({ say: n + ': make the reading item (' + u.lessons.length + ' lessons)', run: (room, st) => {
      const m = Classroom.Courses.CourseWorkMaterials.create(
        Object.assign({ state: 'DRAFT', topicId: st.topic }, read), room);
      st.read = { id: m.id, hash: readHash };
    } });
  } else if (state.read.hash !== readHash) {
    // Classroom can't change an item's links afterwards, so this one is the teacher's to do.
    steps.push({ say: n + ': the reading list changed. Classroom does not let a script change its links: '
      + 'edit "' + read.title + '" by hand, or delete it and run forget("' + u.id + '", "read").' });
  }

  // Most units have one quiz; one with more than 20 questions has two (decision 384). The first keeps the plain names.
  u.quizzes.forEach((quiz, k) => {
    const FORM = k ? 'form' + (k + 1) : 'form', QUIZ = k ? 'quiz' + (k + 1) : 'quiz';
    const quizHash = hash_([quiz.title, quiz.questions, CONFIG.pointsPerQuestion]);
    const title = n + ' practice quiz: ' + quiz.title;
    const which = u.quizzes.length > 1 ? 'quiz ' + (k + 1) : 'the quiz';
    if (!state[FORM]) {
      steps.push({ say: n + ': make the form for ' + which, run: (room, st) => {
        const form = FormApp.create(title);
        st[FORM] = { id: form.getId(), url: form.getPublishedUrl(), hash: '' };
      } });
    }
    if (!state[FORM] || state[FORM].hash !== quizHash) {
      const answered = state[FORM] && state[FORM].hash ? FormApp.openById(state[FORM].id).getResponses().length : 0;
      if (answered) {
        steps.push({ say: n + ': ' + which + ' changed, but ' + answered + ' student(s) already answered it. Left as it is.' });
      } else {
        steps.push({ say: n + ': write ' + quiz.questions.length + ' questions for ' + which, run: (room, st) => {
          fillForm_(FormApp.openById(st[FORM].id), title, u, quiz);
          st[FORM].hash = quizHash;
        } });
      }
    }
    if (!state[QUIZ]) {
      steps.push({ say: n + ': make the assignment for ' + which + ' (practice: ungraded)', run: (room, st) => {
        // No maxPoints: Classroom then calls it ungraded. The score lives in the form (Stuart, decision 383).
        st[QUIZ] = { id: Classroom.Courses.CourseWork.create({
          title, workType: 'ASSIGNMENT', state: 'DRAFT', topicId: st.topic,
          description: 'This is practice: your score is for you and doesn\'t count toward a grade. Read the unit\'s '
            + 'lessons first; you may look back at them. Your score and the reason for each answer show when you send '
            + 'it, and you can take it again.',
          materials: [{ link: { url: st[FORM].url, title } }],
        }, room).id };
      } });
    }
  });

  u.tasks.forEach((t, k) => {
    const have = (state.tasks || [])[k], h = hash_(t), title = 'At the shop: ' + t.title;
    if (!have) {
      steps.push({ say: n + ': make the question "' + title + '"', run: (room, st) => {
        st.tasks = st.tasks || [];
        st.tasks[k] = { hash: h, id: Classroom.Courses.CourseWork.create({
          title, description: t.prompt, workType: 'SHORT_ANSWER_QUESTION', state: 'DRAFT', topicId: st.topic,
        }, room).id };
      } });
    } else if (have.hash !== h) {
      steps.push({ say: n + ': update the question "' + title + '"', run: (room, st) => {
        Classroom.Courses.CourseWork.patch({ title, description: t.prompt }, room, have.id,
          { updateMask: 'title,description' });
        st.tasks[k].hash = h;
      } });
    }
  });
  return steps;
}

function readItem_(u, n) {
  return {
    title: n + ' lessons: ' + u.title,
    description: u.summary + '\n\nRead them in order. Each takes about 5 minutes.',
    materials: u.lessons.map(l => ({ link: { url: l.url, title: l.title } })),   // Classroom takes up to 20
  };
}

/** Writes the quiz into the form, replacing what was there. Only ever called when nobody has answered. */
function fillForm_(form, title, u, quiz) {
  form.getItems().forEach(it => form.deleteItem(it));
  form.setTitle(title)
    .setDescription('Practice: take it as often as you like. Every question comes from this unit\'s lessons, and you may look back at them.')
    .setIsQuiz(true)
    .setCollectEmail(true)
    .setLimitOneResponsePerUser(false)
    .setShuffleQuestions(true);
  const lesson = {};
  u.lessons.forEach(l => { lesson[l.key] = l; });
  quiz.questions.forEach(q => {
    const from = lesson[q.lesson];
    const note = () => FormApp.createFeedback().setText(q.why).addLink(from.url, 'Lesson: ' + from.title).build();
    const item = form.addMultipleChoiceItem();
    item.setTitle(q.q)
      .setChoices(q.choices.map((c, i) => item.createChoice(c, i === q.answer)))
      .setPoints(CONFIG.pointsPerQuestion)
      .setRequired(true)
      .setFeedbackForCorrect(note())
      .setFeedbackForIncorrect(note());
  });
}

// ---------------------------------------------------------------------------------------------- reading

function readCourse_() {
  const r = UrlFetchApp.fetch(CONFIG.source, { muteHttpExceptions: true });
  if (r.getResponseCode() !== 200) throw new Error('Could not read the course from GitHub (' + r.getResponseCode() + '). Try again later.');
  const doc = JSON.parse(r.getContentText('UTF-8'));
  if (doc.format !== 2) throw new Error('The course file has a new format: get the newest Code.gs.');
  const course = doc.courses.filter(c => c.id === CONFIG.course)[0];
  if (!course) throw new Error('No course "' + CONFIG.course + '" in the file.');
  course.units = course.units.slice(0, CONFIG.units);
  course.units.forEach(u => {
    if (!u.lessons.length || u.lessons.length > 20) throw new Error(u.id + ': a reading item takes 1 to 20 lessons.');
    u.quizzes.forEach(z => z.questions.forEach(q => {
      if (q.choices.length !== 4 || !(q.answer >= 0 && q.answer < 4) || !u.lessons.some(l => l.key === q.lesson)) {
        throw new Error(u.id + ': a broken question: ' + q.q);
      }
    }));
  });
  return course;
}

/** The one class with this name that you teach, or null. */
function findClass_() {
  const found = [];
  let page;
  do {
    const r = Classroom.Courses.list({ teacherId: 'me', courseStates: ['ACTIVE', 'PROVISIONED'], pageSize: 100, pageToken: page });
    (r.courses || []).forEach(c => { if (c.name.trim() === CONFIG.className) found.push(c); });
    page = r.nextPageToken;
  } while (page);
  if (found.length > 1) throw new Error('You teach ' + found.length + ' classes named "' + CONFIG.className + '". Rename or archive the extra one.');
  return found[0] || null;
}

function rightAccount_() {
  const who = Session.getEffectiveUser().getEmail();
  if (!who.toLowerCase().endsWith('@' + CONFIG.domain)) {
    throw new Error('You are signed in as ' + (who || 'an unknown account') + '. Open this script with your @' + CONFIG.domain + ' account.');
  }
  return who;
}

/** Makes the class if it isn't there, and turns it on. A new class is PROVISIONED until then; found by name next run. */
function makeClass_(room) {
  if (!room) {
    try {
      room = Classroom.Courses.create({ name: CONFIG.className, section: CONFIG.section, ownerId: 'me' });
    } catch (e) {
      throw new Error('Google would not let this account make a class: ' + e.message + '. In admin.google.com, check that Classroom is on for it.');
    }
    console.log('Made the class "' + CONFIG.className + '". Nobody is in it yet.');
  }
  if (room.courseState !== 'ACTIVE') {
    try {
      room = Classroom.Courses.patch({ courseState: 'ACTIVE' }, room.id, { updateMask: 'courseState' });
    } catch (e) {
      throw new Error('The class is made but not turned on: ' + e.message + '. Open classroom.google.com, accept "' + CONFIG.className + '", then run build again.');
    }
  }
  return room;
}

/** A reading list of dead links is worse than none: the first lesson's page must answer before anything is made. */
function lessonsAreLive_(course) {
  const url = course.units[0].lessons[0].url;
  const code = UrlFetchApp.fetch(url, { muteHttpExceptions: true, followRedirects: false }).getResponseCode();
  if (code !== 200) throw new Error('The lesson pages are not live yet (' + url + ' answered ' + code + ').');
}

// ---------------------------------------------------------------------------------------------- what was made

function load_(unit) {
  return JSON.parse(PropertiesService.getScriptProperties().getProperty('unit.' + unit) || '{}');
}

function save_(unit, state) {
  PropertiesService.getScriptProperties().setProperty('unit.' + unit, JSON.stringify(state));
}

/** After you delete an item by hand: forget("u03", "read" | "quiz" | "form" | "quiz2" | "form2" | "tasks") lets build make it again. */
function forget(unit, what) {
  const state = load_(unit);
  delete state[what];
  save_(unit, state);
  console.log('Forgot ' + unit + ' ' + what + '. Run build to make it again.');
}

function hash_(x) {
  return Utilities.base64Encode(Utilities.computeDigest(Utilities.DigestAlgorithm.SHA_256, JSON.stringify(x), Utilities.Charset.UTF_8));
}
