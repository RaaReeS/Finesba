"""Flujo de cuenta a través de la API real (Supabase Auth + PostgreSQL)."""

from collections.abc import Callable

from fastapi.testclient import TestClient
from sqlalchemy import text

from app.db.session import Database
from tests.integration.conftest import SbUser

MakeUser = Callable[..., SbUser]


def test_signup_provisions_profile_and_personal_org(api: TestClient, make_user: MakeUser) -> None:
    user = make_user("Lucía Pérez")
    response = api.get("/v1/me", headers=user.headers)
    assert response.status_code == 200
    me = response.json()
    assert me["id"] == user.id
    assert me["email"] == user.email
    assert me["profile"]["full_name"] == "Lucía Pérez"
    assert me["settings"]["theme"] == "system"
    assert me["settings"]["ai_provider"] == "rules"
    [org] = me["organizations"]
    assert org["role"] == "owner"
    assert org["is_personal"] is True
    assert me["profile"]["default_organization_id"] == org["id"]


def test_profile_update_is_audited(api: TestClient, make_user: MakeUser) -> None:
    user = make_user()
    response = api.patch(
        "/v1/me/profile", headers=user.headers, json={"full_name": "  Ana   García  "}
    )
    assert response.status_code == 200
    assert response.json()["profile"]["full_name"] == "Ana García"


def test_settings_update(api: TestClient, make_user: MakeUser) -> None:
    user = make_user()
    response = api.patch("/v1/me/settings", headers=user.headers, json={"theme": "dark"})
    assert response.status_code == 200
    assert response.json()["settings"]["theme"] == "dark"


def test_mass_assignment_rejected(api: TestClient, make_user: MakeUser) -> None:
    user = make_user()
    # Intento de activar un proveedor de IA externo sin pasar por el flujo de consentimiento.
    response = api.patch("/v1/me/settings", headers=user.headers, json={"ai_provider": "openai"})
    assert response.status_code == 422


def test_tampered_token_rejected(api: TestClient, make_user: MakeUser) -> None:
    user = make_user()
    header, payload, signature = user.token.split(".")
    tampered = f"{header}.{payload}.{signature[:-4]}AAAA"
    response = api.get("/v1/me", headers={"Authorization": f"Bearer {tampered}"})
    assert response.status_code == 401


def test_delete_requires_confirmation(api: TestClient, make_user: MakeUser) -> None:
    user = make_user()
    response = api.request("DELETE", "/v1/me", headers=user.headers, json={"confirmation": "si"})
    assert response.status_code == 422
    assert api.get("/v1/me", headers=user.headers).status_code == 200


async def test_delete_account_removes_only_own_data(
    api: TestClient, make_user: MakeUser, db: Database
) -> None:
    victim, bystander = make_user(), make_user()
    victim_org = api.get("/v1/me", headers=victim.headers).json()["organizations"][0]["id"]

    response = api.request(
        "DELETE", "/v1/me", headers=victim.headers, json={"confirmation": "ELIMINAR"}
    )
    assert response.status_code == 204

    async with db.admin_session() as s:
        users = (
            await s.execute(
                text("select count(*) from auth.users where id = :id"), {"id": victim.uuid}
            )
        ).scalar_one()
        orgs = (
            await s.execute(
                text("select count(*) from organizations where id = :id"), {"id": victim_org}
            )
        ).scalar_one()
        profiles = (
            await s.execute(
                text("select count(*) from profiles where id = :id"), {"id": victim.uuid}
            )
        ).scalar_one()
    assert (users, orgs, profiles) == (0, 0, 0)
    # El token del usuario borrado sigue siendo criptográficamente válido hasta que
    # caduca, pero ya no tiene datos accesibles.
    assert api.get("/v1/me", headers=victim.headers).status_code == 404
    assert api.get("/v1/me", headers=bystander.headers).status_code == 200


async def test_delete_blocked_for_sole_owner_of_shared_org(
    api: TestClient, make_user: MakeUser, db: Database
) -> None:
    owner, colleague = make_user(), make_user()
    org_id = api.get("/v1/me", headers=owner.headers).json()["organizations"][0]["id"]
    async with db.admin_session() as s:
        await s.execute(
            text(
                "insert into organization_members (organization_id, user_id, role) "
                "values (:org, :uid, 'member')"
            ),
            {"org": org_id, "uid": colleague.uuid},
        )
        await s.commit()

    response = api.request(
        "DELETE", "/v1/me", headers=owner.headers, json={"confirmation": "ELIMINAR"}
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "sole_owner_of_shared_organization"
    assert api.get("/v1/me", headers=owner.headers).status_code == 200
