-- Delta migration for projects that already applied
-- 20260824000000_auth_profiles_and_assessments.sql: updates handle_new_user()
-- to also populate profiles.full_name from user metadata (the frontend now
-- sends full_name = username at signup, since the Supabase dashboard's Users
-- list reads that key for its "Display Name" column). create or replace only
-- touches the function body -- it does not affect the existing
-- profiles/assessments tables or any data already in them.
--
-- Not needed for a brand-new project: the base migration file above already
-- includes this in its handle_new_user() definition.

create or replace function public.handle_new_user () returns trigger language plpgsql security definer
set
  search_path = public as $$
begin
  insert into public.profiles (id, username, full_name)
  values (
    new.id,
    coalesce(new.raw_user_meta_data->>'username', 'user_' || substr(new.id::text, 1, 8)),
    new.raw_user_meta_data->>'full_name'
  );
  return new;
exception
  when unique_violation then
    raise exception 'username_taken' using errcode = '23505';
end;
$$;
