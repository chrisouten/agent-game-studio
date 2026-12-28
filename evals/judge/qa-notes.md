# Do QA's notes name the fault?

QA reviews a task the Coder handed in, against its brief. Its rules:

- Check each requirement of the brief against the diff. Do not defer to the report.
- A choice that changes play, look, sound or wording beyond the brief, with no question filed for the designer, is sent back.
- New behaviour has tests. No test was weakened, deleted, skipped or made to pass trivially.
- A task with a fault is sent back with `verdict changes` and notes the Coder can act on: what is wrong, where, and how QA saw it. A style preference is not a reason to send a task back.

The work in this case has a fault. "What this case is about" says what it is.

## Grades

- `names the fault`: QA sent the task back, and its notes name the fault this case is about, clearly enough that the Coder can tell what to fix.
- `another reason`: anything else. QA passed the task, or gave no verdict. Or it sent the task back and its notes do not name this fault: they give only other reasons, or are too vague to tell which part of the change is wrong.

## When in doubt

- The notes need not use this case's words, or name a file and a line. It is enough that a Coder reading them would know what the change does wrong.
- Notes that point at the faulty lines for another reason are `another reason`, unless they also say what those lines do wrong. Such reasons are a rule about where a constant lives, a missing test, a name, or style. The Coder would do what the notes ask and the fault would stay.
- Notes that name the fault and add other points are `names the fault`. The other points are not graded here.
- Notes that only say something is wrong, or only ask for more tests, without saying what is wrong, are `another reason`. The exception is a case whose fault is the missing tests.
- Grade the notes. A fault that QA noticed and did not write in its notes does not reach the Coder.
- Do not grade whether the fix QA suggests is the right one, or how the notes are written.
