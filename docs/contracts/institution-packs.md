# Institution packs: the school modules for every kind of institution (contract for the web, 30 Dec 2026; DRAFT until C1's C commits land)

Today only the business type `education` has the institution modules (classes, students, fees, dues, announcements). This gives the same modules to the other institutions, with their own words.

## Which types get what (new pack versions)

| Type | Modules added | Words | Who receives messages |
|---|---|---|---|
| education (school) | (has them) | Class, Section, Student, Parent | the parent / guardian |
| preschool | programmes, fees, dues | Class, Section, Child, Parent | the parent |
| coaching | programmes, fees, dues | Batch, Group, Student, Parent | the parent, or the student if an adult |
| skills_training | programmes, fees, dues | Course, Batch, Trainee, (none) | the trainee (adult) |
| sports_academy | programmes, fees, dues | Batch, Group, Student, Parent | the parent, or the student if an adult |
| arts_music | programmes, fees, dues | Course, Batch, Student, Parent | the parent, or the student if an adult |
| online_courses | programmes, fees, dues | Course, Batch, Learner, (none) | the learner (adult) |

All seven keep `campaigns` (announcements, fee reminders) and the school messages of `docs/contracts/school-messages.md`. Children's rules (ADR 0084 part 5) apply to every one of them: a child is never a contact; marks and attendance are never stored.

## Adults who write for themselves
- A student record has a guardian contact today (required). For the types marked **adult learners** (skills_training, online_courses; optional in coaching, sports_academy, arts_music), the student may be **their own contact**: the "guardian" field is the student themselves, and the screens say "Student's phone" instead of "Parent's phone".
- The database allows it only in a pack marked adult learners; in a school or preschool the guardian stays a separate adult.

## Words (pack labels, en / te / hi / kn; the web reads these keys, falling back to the school words)
- `word.programme`, `word.programmes` (Class / Batch / Course)
- `word.group`, `word.groups` (Section / Group / Batch)
- `word.student`, `word.students` (Student / Child / Trainee / Learner)
- `word.guardian`, `word.guardians` (Parent / none for adult learners)
- `word.fee_plan` (Fee plan / Course fee)
- `nav.item.programmes`, `nav.item.students`, `nav.item.admissions`, `nav.item.fees`, `nav.item.announcements` (menu names per type)
- `pack.adult_learners`: `"true"` / `"optional"` / absent (the screens decide the phone label from it)

## Existing workspaces
- A workspace keeps its pack version until it is moved. New pack versions apply to new workspaces at once.
- On production, workspaces of these types are today only the owner's test businesses (preschool, coaching and skills_training are among the 15 test businesses). Moving them to the new versions is part of the release and is asked of the owner then. 0 real workspaces are affected (read only, checked at release time again).
