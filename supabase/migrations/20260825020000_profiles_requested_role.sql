-- Adds a purely cosmetic "requested role" hint to profiles, captured from
-- signup metadata, shown to an Administrator reviewing a pending account.
-- It has zero effect on any authorization decision anywhere in the schema
-- -- admin_update_staff() is still the only path that sets the real role,
-- and it does not read this column.
--
-- Folded directly into handle_new_user() rather than a separate trigger.
-- The constraint that matters is narrower than "metadata must never be
-- read at all": metadata must never be able to set the REAL role. role and
-- status are still absent from the insert's column list below, so they
-- still fall through to their column defaults ('Teacher' / 'pending')
-- regardless of what a signup request contains -- that guarantee is
-- unchanged. Writing a separate, purely-cosmetic column in the same insert
-- doesn't touch it. An earlier draft of this migration used a second
-- trigger relying on alphabetical firing order to run after this one --
-- that was a correctness guarantee resting on a naming convention, not a
-- real one, and has been removed.
--
-- Applied manually: Supabase dashboard > SQL Editor > New query > paste and
-- run. Additive only.

begin;

alter table public.profiles
add column requested_role text check (
  requested_role is null
  or requested_role in ('Teacher', 'Counsellor', 'Administrator')
);

-- role/status remain absent from the insert column list -- they fall
-- through to their column defaults, exactly as before this migration.
-- requested_role is validated inline against the same three values and
-- silently set to null (not raised) if metadata contains anything else --
-- a malformed display hint is not worth failing signup over.
create or replace function public.handle_new_user () returns trigger language plpgsql security definer
set
  search_path = public as $$
declare
  requested text;
begin
  requested := new.raw_user_meta_data->>'requested_role';
  if requested is not null and requested not in ('Teacher', 'Counsellor', 'Administrator') then
    requested := null;
  end if;

  insert into public.profiles (id, username, full_name, school_id, requested_role)
  values (
    new.id,
    coalesce(new.raw_user_meta_data->>'username', 'user_' || substr(new.id::text, 1, 8)),
    new.raw_user_meta_data->>'full_name',
    '00000000-0000-0000-0000-000000000001',
    requested
  );
  return new;
exception
  when unique_violation then
    raise exception 'username_taken' using errcode = '23505';
end;
$$;

commit;
