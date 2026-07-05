-- 教师端登录邮箱：yuntaoooli@163.com

create table if not exists students (
  class_id text not null,
  student_id text not null,
  name text not null,
  updated_at timestamptz not null,
  primary key (class_id, student_id)
);

create table if not exists submissions (
  id text primary key,
  class_id text not null,
  student_id text not null,
  exam_id text not null,
  total_score double precision not null,
  total_max double precision not null,
  submitted_at timestamptz not null,
  unique (class_id, student_id, exam_id)
);

create table if not exists scores (
  submission_id text not null references submissions(id) on delete cascade,
  question_id text not null,
  score double precision not null,
  primary key (submission_id, question_id)
);

alter table students enable row level security;
alter table submissions enable row level security;
alter table scores enable row level security;

drop policy if exists "students public upsert" on students;
drop policy if exists "students public update" on students;
drop policy if exists "submissions public upsert" on submissions;
drop policy if exists "submissions public update" on submissions;
drop policy if exists "scores public upsert" on scores;
drop policy if exists "scores public update" on scores;
drop policy if exists "students teacher read" on students;
drop policy if exists "submissions teacher read" on submissions;
drop policy if exists "scores teacher read" on scores;

create policy "students public upsert"
on students for insert to anon
with check (true);

create policy "students public update"
on students for update to anon
using (true)
with check (true);

create policy "submissions public upsert"
on submissions for insert to anon
with check (true);

create policy "submissions public update"
on submissions for update to anon
using (true)
with check (true);

create policy "scores public upsert"
on scores for insert to anon
with check (true);

create policy "scores public update"
on scores for update to anon
using (true)
with check (true);

create policy "students teacher read"
on students for select to authenticated
using ((auth.jwt() ->> 'email') = 'yuntaoooli@163.com');

create policy "submissions teacher read"
on submissions for select to authenticated
using ((auth.jwt() ->> 'email') = 'yuntaoooli@163.com');

create policy "scores teacher read"
on scores for select to authenticated
using ((auth.jwt() ->> 'email') = 'yuntaoooli@163.com');
