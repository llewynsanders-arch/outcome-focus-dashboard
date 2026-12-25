-- Metadata only. No auth users or planner rows are selected.
-- Missing rows or permissions are inconclusive. Review policy expressions
-- privately in the project console. Never publish sensitive policy literals.
begin read only;
select c.relrowsecurity as rls_enabled, c.relforcerowsecurity as force_rls,
       pg_get_userbyid(c.relowner) in ('anon','authenticated') as client_owns_table
from pg_class c where c.oid='public.life_management_data'::regclass;

select column_name, data_type, is_nullable
from information_schema.columns
where table_schema='public' and table_name='life_management_data'
order by ordinal_position;

select r.rolname, r.rolbypassrls, r.rolsuper,
       has_table_privilege(r.oid, 'public.life_management_data','SELECT') as can_read,
       has_table_privilege(r.oid, 'public.life_management_data','INSERT') as can_insert,
       has_table_privilege(r.oid, 'public.life_management_data','UPDATE') as can_update,
       has_table_privilege(r.oid, 'public.life_management_data','DELETE') as can_delete
from pg_roles r where r.rolname in ('anon','authenticated');

select cmd, permissive, roles, qual is not null as has_using,
       with_check is not null as has_check
from pg_policies where schemaname='public' and tablename='life_management_data';
rollback;
