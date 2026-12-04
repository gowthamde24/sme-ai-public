-- Who has this task or job (2 Dec 2026; docs/contracts/employees.md; C2's "Who does it" card): the task's json and the job's meta json carry the AI employee that has it now.
--   * app.task_json: one more key `employee_id` (tasks.ai_employee_id; null = the default employee). Used by GET /tasks, GET /tasks/{id} and every other answer that shows a task.
--   * app.job_meta_json: one more key `ai_employee_id` (jobs_meta.ai_employee_id); the API shows it as `employee_id` on the job.
-- ADDITIVE: an older API ignores a key it does not read (the older strict task model would refuse it: deploy the API of this release with or after this migration, as with every json change).
create or replace function app.task_json(t public.tasks) returns jsonb
language sql
stable
set search_path = ''
as $$
  select jsonb_build_object('id', t.id, 'status', t.status, 'instruction', t.instruction, 'language', t.language, 'template', t.template, 'question', t.question,
           'plan', t.plan, 'estimate', t.estimate, 'estimated_paise', t.estimated_paise, 'cap_paise', t.cap_paise, 'spent_paise', t.spent_paise, 'pause_reason', t.pause_reason,
           'plan_sha256', t.plan_sha256, 'progress', app.task_counts(t.id), 'approved_at', t.approved_at, 'finished_at', t.finished_at, 'created_at', t.created_at, 'updated_at', t.updated_at,
           'origin', t.origin, 'employee_id', t.ai_employee_id)
$$;

create or replace function app.job_meta_json(m public.jobs_meta) returns jsonb
language sql
stable
set search_path = ''
as $$
  select jsonb_build_object('id', m.id, 'kind', m.kind, 'custom_name', m.custom_name, 'finds_out', m.finds_out, 'enabled', m.enabled, 'created_at', m.created_at, 'ai_employee_id', m.ai_employee_id)
$$;
