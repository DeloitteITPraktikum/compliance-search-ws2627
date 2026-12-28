-- Tabellen chats und chat_turns: gespeicherte Chatverläufe je Nutzer (DEL-143).
--
-- Geschrieben und gelesen werden sie von backend/src/compliance_search/chats/chat_store.py.
-- Wird ein Konto oder ein Chat gelöscht, verschwinden die zugehörigen Zeilen mit.

create table chats (
  id uuid primary key,
  -- Benutzernamen sind eindeutig und werden nie geändert (siehe create_users.sql).
  username text not null references users (username) on delete cascade,
  title text not null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index chats_username_updated_at_idx on chats (username, updated_at desc);

create table chat_turns (
  -- "<chat_id>#<Nummer>", gezählt ab 1 je Chat.
  id text primary key generated always as (chat_id::text || '#' || turn_number::text) stored,
  chat_id uuid not null references chats (id) on delete cascade,
  -- Zum Sortieren, denn als Text käme "#10" vor "#2".
  turn_number int not null,
  question text not null,
  -- Die vollständige Antwort von POST /ask: answer, citations und retrieved.
  response jsonb not null,
  created_at timestamptz not null default now(),
  unique (chat_id, turn_number)
);

-- RLS an und keine Policy: über den öffentlichen Schlüssel (anon) kommt
-- niemand an die Tabellen, nur das Backend mit dem service_role-Schlüssel.
alter table chats enable row level security;
alter table chat_turns enable row level security;

-- Speichert eine Frage mit Antwort und legt den Chat bei der ersten Frage an.
-- Alles läuft in einer Transaktion. Die Chat-ID kommt vom Browser, deshalb
-- bricht die Funktion ab, wenn der Chat einem anderen Nutzer gehört.
create function save_chat_turn(
  p_chat_id uuid,
  p_username text,
  p_question text,
  p_response jsonb
)
returns void
language plpgsql
set search_path = public
as $$
begin
  -- Sperrt die Zeile des Chats bis zum Ende der Transaktion. Zwei gleichzeitige
  -- Fragen im selben Chat bekommen deshalb nie dieselbe Nummer.
  insert into chats (id, username, title)
  values (p_chat_id, p_username, left(p_question, 200))
  on conflict (id) do update set updated_at = now()
    where chats.username = excluded.username;

  if not found then
    raise exception 'chat belongs to another user';
  end if;

  insert into chat_turns (chat_id, turn_number, question, response)
  select p_chat_id, coalesce(max(turn_number), 0) + 1, p_question, p_response
  from chat_turns
  where chat_id = p_chat_id;
end;
$$;

revoke execute on function save_chat_turn(uuid, text, text, jsonb) from public, anon, authenticated;
grant execute on function save_chat_turn(uuid, text, text, jsonb) to service_role;
