-- Tabelle evaluation_runs: Läufe des Graders mit der Backend-Config (DEL-133).
--
-- Geschrieben wird sie von evals/grade_authenticated.py mit --save, also vom
-- GitHub-Workflow evaluate_compliance_search.yml. Lokale Läufe liegen in out/grader/.
-- Zugangsdaten und die URL des bewerteten Backends werden nicht gespeichert.

create table evaluation_runs (
  run_number bigint generated always as identity primary key,
  -- GraderReport#0001, GraderReport#0002, ... Ab 10000 wird die Nummer länger;
  -- lpad mit fester Länge 4 würde sie sonst abschneiden.
  id text not null unique generated always as (
    'GraderReport#' || lpad(run_number::text, greatest(length(run_number::text), 4), '0')
  ) stored,
  created_at timestamptz not null default now(),
  target text not null check (target in ('lokal', 'web')),
  backend_config jsonb not null,
  report jsonb not null
);

-- RLS an und keine Policy: über den öffentlichen Schlüssel (anon) kommt
-- niemand an die Tabelle, nur der Grader mit dem service_role-Schlüssel.
alter table evaluation_runs enable row level security;
