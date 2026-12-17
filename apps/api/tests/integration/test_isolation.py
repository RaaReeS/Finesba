"""Aislamiento entre usuarios y organizaciones aplicado por PostgreSQL (RLS).

Estos tests consultan la base de datos directamente con la identidad de un
usuario, sin pasar por los filtros de la API: demuestran que, aunque un
endpoint tuviera un fallo, la base de datos no devolvería datos ajenos.
"""

import uuid
from collections.abc import Callable

import pytest
from sqlalchemy import inspect as sa_inspect
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.db import models
from app.db.session import Database, current_role
from tests.integration.conftest import SbUser

MakeUser = Callable[..., SbUser]


async def org_of(db: Database, user: SbUser) -> uuid.UUID:
    async with db.admin_session() as s:
        org_id: uuid.UUID = (
            await s.execute(
                text("select organization_id from organization_members where user_id = :u"),
                {"u": user.uuid},
            )
        ).scalar_one()
    return org_id


async def test_user_session_runs_as_authenticated_even_after_commit(
    db: Database, make_user: MakeUser
) -> None:
    user = make_user()
    async with db.user_session(user.claims_user) as s:
        assert await current_role(s) == "authenticated"
        await s.commit()
        assert await current_role(s) == "authenticated"


async def test_users_only_see_their_own_rows(db: Database, make_user: MakeUser) -> None:
    alice, bob = make_user(), make_user()
    bob_org = await org_of(db, bob)
    async with db.user_session(alice.claims_user) as s:
        orgs = (await s.execute(text("select id from organizations"))).scalars().all()
        profiles = (await s.execute(text("select id from profiles"))).scalars().all()
        settings = (await s.execute(text("select user_id from user_settings"))).scalars().all()
        members = (
            (await s.execute(text("select user_id from organization_members"))).scalars().all()
        )
        audit = (await s.execute(text("select actor_id from audit_logs"))).scalars().all()
        targeted = (
            await s.execute(text("select id from organizations where id = :o"), {"o": bob_org})
        ).all()
    assert bob_org not in orgs and len(orgs) == 1
    assert profiles == [alice.uuid]
    assert settings == [alice.uuid]
    assert set(members) == {alice.uuid}
    assert set(audit) == {alice.uuid}
    assert targeted == []


async def test_cannot_write_into_another_organization(db: Database, make_user: MakeUser) -> None:
    alice, bob = make_user(), make_user()
    bob_org = await org_of(db, bob)
    async with db.user_session(alice.claims_user) as s:
        with pytest.raises(DBAPIError, match="row-level security"):
            await s.execute(
                text("insert into suppliers (organization_id, name) values (:o, 'Intruso SL')"),
                {"o": bob_org},
            )


async def test_cannot_modify_or_delete_another_organization(
    db: Database, make_user: MakeUser
) -> None:
    alice, bob = make_user(), make_user()
    bob_org = await org_of(db, bob)
    async with db.user_session(alice.claims_user) as s:
        updated = await s.execute(
            text("update organizations set name = 'Hackeada' where id = :o"), {"o": bob_org}
        )
        deleted = await s.execute(text("delete from organizations where id = :o"), {"o": bob_org})
        await s.commit()
    assert updated.rowcount == 0  # type: ignore[attr-defined]
    assert deleted.rowcount == 0  # type: ignore[attr-defined]


async def test_can_write_into_own_organization(db: Database, make_user: MakeUser) -> None:
    alice = make_user()
    own_org = await org_of(db, alice)
    async with db.user_session(alice.claims_user) as s:
        await s.execute(
            text(
                "insert into suppliers (organization_id, name, tax_id) "
                "values (:o, 'Papelería Sol SL', 'b-12345678')"
            ),
            {"o": own_org},
        )
        normalized = (
            await s.execute(
                text("select normalized_tax_id from suppliers where organization_id = :o"),
                {"o": own_org},
            )
        ).scalar_one()
        await s.commit()
    assert normalized == "B12345678"


async def test_viewer_can_read_but_not_write(db: Database, make_user: MakeUser) -> None:
    owner, viewer = make_user(), make_user()
    org = await org_of(db, owner)
    async with db.admin_session() as s:
        await s.execute(
            text("insert into organization_members values (:o, :u, 'viewer')"),
            {"o": org, "u": viewer.uuid},
        )
        await s.commit()
    async with db.user_session(viewer.claims_user) as s:
        visible = (
            await s.execute(text("select id from organizations where id = :o"), {"o": org})
        ).all()
        assert len(visible) == 1
        with pytest.raises(DBAPIError, match="row-level security"):
            await s.execute(
                text("insert into suppliers (organization_id, name) values (:o, 'X')"), {"o": org}
            )


async def test_admin_cannot_escalate_to_owner(db: Database, make_user: MakeUser) -> None:
    owner, admin = make_user(), make_user()
    org = await org_of(db, owner)
    async with db.admin_session() as s:
        await s.execute(
            text("insert into organization_members values (:o, :u, 'admin')"),
            {"o": org, "u": admin.uuid},
        )
        await s.commit()
    async with db.user_session(admin.claims_user) as s:
        with pytest.raises(DBAPIError, match="row-level security"):
            await s.execute(
                text(
                    "update organization_members set role = 'owner' "
                    "where organization_id = :o and user_id = :u"
                ),
                {"o": org, "u": admin.uuid},
            )
    async with db.user_session(admin.claims_user) as s:
        demoted = await s.execute(
            text(
                "update organization_members set role = 'viewer' "
                "where organization_id = :o and user_id = :u"
            ),
            {"o": org, "u": owner.uuid},
        )
        await s.commit()
    assert demoted.rowcount == 0  # type: ignore[attr-defined]


async def test_audit_log_is_append_only(db: Database, make_user: MakeUser) -> None:
    alice = make_user()
    async with db.user_session(alice.claims_user) as s:
        with pytest.raises(DBAPIError, match="permission denied"):
            await s.execute(text("delete from audit_logs"))


async def test_anonymous_role_has_no_access(db: Database) -> None:
    async with db.admin_session() as s:
        await s.execute(text("set local role anon"))
        with pytest.raises(DBAPIError, match="permission denied"):
            await s.execute(text("select * from organizations"))


async def test_system_categories_visible_and_read_only(db: Database, make_user: MakeUser) -> None:
    alice = make_user()
    async with db.user_session(alice.claims_user) as s:
        count = (
            await s.execute(text("select count(*) from categories where organization_id is null"))
        ).scalar_one()
        changed = await s.execute(text("update categories set name = 'X'"))
        await s.commit()
    assert count == 12
    assert changed.rowcount == 0  # type: ignore[attr-defined]


async def test_orm_models_match_database_schema(db: Database) -> None:
    async with db.admin_session() as s:
        conn = await s.connection()
        db_columns = await conn.run_sync(
            lambda sync_conn: {
                table: {c["name"] for c in sa_inspect(sync_conn).get_columns(table)}
                for table in models.Base.metadata.tables
            }
        )
    for table_name, table in models.Base.metadata.tables.items():
        missing = {c.name for c in table.columns} - db_columns[table_name]
        assert not missing, f"{table_name}: columnas del modelo inexistentes en la BD: {missing}"
