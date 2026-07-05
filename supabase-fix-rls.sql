drop policy if exists "students public upsert" on students;
drop policy if exists "students public update" on students;
drop policy if exists "submissions public upsert" on submissions;
drop policy if exists "submissions public update" on submissions;
drop policy if exists "scores public upsert" on scores;
drop policy if exists "scores public update" on scores;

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
