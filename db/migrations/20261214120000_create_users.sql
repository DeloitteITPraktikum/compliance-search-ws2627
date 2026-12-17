-- Tabelle users: Konten für Login und Rollen (DEL-128).
--
-- Geschrieben und gelesen wird sie von backend/src/compliance_search/auth/user_store.py.
-- Passwörter werden nur als Argon2-Hash gespeichert (password_hash), nie im Klartext.
-- Benutzernamen sind kleingeschrieben, die Prüfung unten erzwingt das.

create table users (
  id uuid primary key default gen_random_uuid(),
  username text not null unique check (username = lower(username)),
  display_name text not null,
  password_hash text not null,
  role text not null check (role in ('user', 'admin')),
  created_at timestamptz not null default now()
);

-- RLS an und keine Policy: über den öffentlichen Schlüssel (anon) kommt
-- niemand an die Tabelle, nur das Backend mit dem service_role-Schlüssel.
alter table users enable row level security;
