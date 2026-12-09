-- Align allowed chunk unit types with the Python Chunk model.

begin;

alter table public.chunks
drop constraint chunks_unit_type_check;

alter table public.chunks
add constraint chunks_unit_type_check
check (
    unit_type in (
        'article',
        'recital',
        'annex',
        'paragraph',
        'module',
        'chapter'
    )
);

commit;
