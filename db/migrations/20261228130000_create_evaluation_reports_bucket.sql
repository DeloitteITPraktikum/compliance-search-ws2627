-- Bucket evaluation_reports: ein PDF-Bericht pro Lauf in evaluation_runs (DEL-133).
--
-- Hochgeladen wird er von evals/grade_authenticated.py mit --save.
-- GraderReport#0001 liegt als GraderReport-0001.pdf im Bucket, weil ein # in
-- einer URL den Rest des Pfads abschneidet.
--
-- Der Bucket ist privat und hat keine Policy: Zugriff haben nur der
-- service_role-Schlüssel und das Supabase-Dashboard.

insert into storage.buckets (id, name, public, allowed_mime_types)
values ('evaluation_reports', 'evaluation_reports', false, array['application/pdf'])
on conflict (id) do nothing;
