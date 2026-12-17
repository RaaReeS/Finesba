"""Documentos a través de la API real (PostgreSQL + Supabase Storage)."""

import uuid
from collections.abc import Callable
from typing import Any
from urllib.parse import quote

import httpx2 as httpx
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.db.session import Database
from app.main import create_app
from tests.factories import make_image, make_pdf
from tests.integration.conftest import (
    PUBLISHABLE_KEY,
    SECRET_KEY,
    SUPABASE_URL,
    SbUser,
    integration_settings,
)

MakeUser = Callable[..., SbUser]


def upload(
    api: TestClient, user: SbUser, data: bytes, filename: str, content_type: str = "application/pdf"
) -> httpx.Response:
    return api.post(
        "/v1/documents",
        content=data,
        headers={**user.headers, "Content-Type": content_type, "X-Filename": quote(filename)},
    )


def storage_objects(folder: str) -> list[str]:
    r = httpx.post(
        f"{SUPABASE_URL}/storage/v1/object/list/documents",
        headers={"apikey": SECRET_KEY},
        json={"prefix": f"{folder}/", "limit": 100, "offset": 0},
        timeout=10,
    )
    r.raise_for_status()
    return [item["name"] for item in r.json() if item.get("id")]


async def storage_path(db: Database, document_id: str) -> str:
    async with db.admin_session() as s:
        path: str = (
            await s.execute(
                text("select storage_path from documents where id = :id"), {"id": document_id}
            )
        ).scalar_one()
    return path


async def test_upload_list_and_signed_download(
    api: TestClient, db: Database, make_user: MakeUser
) -> None:
    user = make_user()
    pdf = make_pdf(pages=2)
    response = upload(api, user, pdf, "Factura enero ñ.pdf")
    assert response.status_code == 201, response.text
    doc: dict[str, Any] = response.json()
    assert doc["original_filename"] == "Factura enero ñ.pdf"
    assert doc["mime_type"] == "application/pdf"
    assert doc["page_count"] == 2
    assert doc["size_bytes"] == len(pdf)
    assert doc["status"] == "pending_processing"
    assert doc["invoice_id"] is not None
    assert doc["duplicate_of"] is None

    # La ruta en Storage solo contiene identificadores generados, nunca el nombre.
    path = await storage_path(db, doc["id"])
    org_id, object_name = path.split("/")
    assert object_name == f"{doc['id']}.pdf"
    assert object_name in storage_objects(org_id)

    # Se crea un trabajo en cola y queda auditado.
    async with db.admin_session() as s:
        job = (
            await s.execute(
                text("select status from processing_jobs where document_id = :d"),
                {"d": doc["id"]},
            )
        ).scalar_one()
        audited = (
            await s.execute(
                text("select count(*) from audit_logs where entity_id = :d and action = :a"),
                {"d": doc["id"], "a": "document.uploaded"},
            )
        ).scalar_one()
    assert job == "queued"
    assert audited == 1

    listed = api.get("/v1/documents", headers=user.headers).json()
    assert listed["total"] == 1
    assert listed["items"][0]["id"] == doc["id"]

    signed = api.get(f"/v1/documents/{doc['id']}/url", headers=user.headers).json()
    assert "token=" in signed["url"]
    file = httpx.get(signed["url"], timeout=10)
    assert file.status_code == 200
    assert file.content == pdf

    download = api.get(
        f"/v1/documents/{doc['id']}/url", params={"download": True}, headers=user.headers
    ).json()
    disposition = httpx.get(download["url"], timeout=10).headers["content-disposition"]
    assert "attachment" in disposition


def test_images_accepted(api: TestClient, make_user: MakeUser) -> None:
    user = make_user()
    png = upload(api, user, make_image("PNG"), "ticket.png", "image/png")
    jpg = upload(api, user, make_image("JPEG"), "foto.jpg", "image/jpeg")
    assert png.status_code == 201 and png.json()["mime_type"] == "image/png"
    assert jpg.status_code == 201 and jpg.json()["mime_type"] == "image/jpeg"


def test_duplicate_is_accepted_but_flagged(api: TestClient, make_user: MakeUser) -> None:
    user = make_user()
    pdf = make_pdf(text="Duplicado")
    first = upload(api, user, pdf, "a.pdf").json()
    second = upload(api, user, pdf, "b.pdf").json()
    assert second["duplicate_of"]["id"] == first["id"]
    assert second["duplicate_of"]["original_filename"] == "a.pdf"


def test_invalid_files_rejected_and_nothing_stored(api: TestClient, make_user: MakeUser) -> None:
    user = make_user()
    fake = upload(api, user, b"no soy un pdf", "factura.pdf")
    assert fake.status_code == 422
    assert fake.json()["error"]["code"] == "invalid_file"

    mismatch = upload(api, user, make_image("PNG"), "factura.pdf")
    assert mismatch.status_code == 422
    assert "extensión" in mismatch.json()["error"]["message"]

    encrypted = upload(api, user, make_pdf(password="x"), "cifrada.pdf")
    assert encrypted.status_code == 422

    missing_name = api.post(
        "/v1/documents",
        content=make_pdf(),
        headers={**user.headers, "Content-Type": "application/pdf"},
    )
    assert missing_name.status_code == 422

    assert api.get("/v1/documents", headers=user.headers).json()["total"] == 0


def test_size_limit_enforced_before_reading(make_user: MakeUser) -> None:
    user = make_user()
    with TestClient(create_app(integration_settings(max_upload_bytes=2048))) as small:
        response = upload(small, user, b"%PDF-" + b"0" * 4000, "grande.pdf")
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "file_too_large"


def test_upload_requires_authentication(api: TestClient) -> None:
    response = api.post("/v1/documents", content=make_pdf(), headers={"X-Filename": "f.pdf"})
    assert response.status_code == 401


async def test_other_organizations_cannot_access_documents(
    api: TestClient, db: Database, make_user: MakeUser
) -> None:
    alice, bob = make_user(), make_user()
    doc = upload(api, alice, make_pdf(), "privada.pdf").json()

    assert api.get("/v1/documents", headers=bob.headers).json()["total"] == 0
    for method, url in [
        ("GET", f"/v1/documents/{doc['id']}/url"),
        ("DELETE", f"/v1/documents/{doc['id']}"),
    ]:
        response = api.request(method, url, headers=bob.headers)
        assert response.status_code == 404, (method, response.text)

    # Defensa en profundidad: ni con su propio token puede Bob leer el objeto
    # directamente de Storage; Alice sí (política RLS de storage.objects).
    path = await storage_path(db, doc["id"])
    direct = f"{SUPABASE_URL}/storage/v1/object/authenticated/documents/{path}"
    bob_get = httpx.get(direct, headers={**bob.headers, "apikey": PUBLISHABLE_KEY}, timeout=10)
    alice_get = httpx.get(direct, headers={**alice.headers, "apikey": PUBLISHABLE_KEY}, timeout=10)
    assert bob_get.status_code in (400, 403, 404)
    assert alice_get.status_code == 200
    # Y el bucket no es público.
    public = httpx.get(f"{SUPABASE_URL}/storage/v1/object/public/documents/{path}", timeout=10)
    assert public.status_code in (400, 404)


async def test_viewer_can_list_but_not_upload_or_delete(
    api: TestClient, db: Database, make_user: MakeUser
) -> None:
    owner, viewer = make_user(), make_user()
    doc = upload(api, owner, make_pdf(), "f.pdf").json()
    async with db.admin_session() as s:
        org_id = (
            await s.execute(
                text("select organization_id from organization_members where user_id = :u"),
                {"u": owner.uuid},
            )
        ).scalar_one()
        await s.execute(
            text(
                "insert into organization_members (organization_id, user_id, role) "
                "values (:o, :u, 'viewer')"
            ),
            {"o": org_id, "u": viewer.uuid},
        )
        await s.execute(
            text("update profiles set default_organization_id = :o where id = :u"),
            {"o": org_id, "u": viewer.uuid},
        )
        await s.commit()

    assert api.get("/v1/documents", headers=viewer.headers).json()["total"] == 1
    assert upload(api, viewer, make_pdf(), "g.pdf").status_code == 403
    assert api.delete(f"/v1/documents/{doc['id']}", headers=viewer.headers).status_code == 403
    assert api.get(f"/v1/documents/{doc['id']}/url", headers=viewer.headers).status_code == 200


async def test_delete_removes_row_and_file(
    api: TestClient, db: Database, make_user: MakeUser
) -> None:
    user = make_user()
    doc = upload(api, user, make_pdf(), "borrar.pdf").json()
    path = await storage_path(db, doc["id"])
    org_id, object_name = path.split("/")

    assert api.delete(f"/v1/documents/{doc['id']}", headers=user.headers).status_code == 204
    assert api.get(f"/v1/documents/{doc['id']}/url", headers=user.headers).status_code == 404
    assert object_name not in storage_objects(org_id)
    async with db.admin_session() as s:
        remaining = (
            await s.execute(
                text("select count(*) from invoices where id = :i"), {"i": doc["invoice_id"]}
            )
        ).scalar_one()
    assert remaining == 0


async def test_validated_invoice_document_cannot_be_deleted(
    api: TestClient, db: Database, make_user: MakeUser
) -> None:
    user = make_user()
    doc = upload(api, user, make_pdf(), "confirmada.pdf").json()
    async with db.admin_session() as s:
        await s.execute(
            text("update invoices set status = 'validated', validated_at = now() where id = :i"),
            {"i": doc["invoice_id"]},
        )
        await s.commit()
    response = api.delete(f"/v1/documents/{doc['id']}", headers=user.headers)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "document_has_validated_invoice"


async def test_account_deletion_removes_stored_files(
    api: TestClient, db: Database, make_user: MakeUser
) -> None:
    user = make_user()
    doc = upload(api, user, make_pdf(), "f.pdf").json()
    org_id = (await storage_path(db, doc["id"])).split("/")[0]
    assert storage_objects(org_id)

    response = api.request(
        "DELETE", "/v1/me", headers=user.headers, json={"confirmation": "ELIMINAR"}
    )
    assert response.status_code == 204
    assert storage_objects(org_id) == []


def test_readiness_reports_storage(api: TestClient) -> None:
    body = api.get("/health/ready").json()
    assert body["checks"]["Almacenamiento"]["status"] == "ok"


def test_unknown_document_id_is_404(api: TestClient, make_user: MakeUser) -> None:
    user = make_user()
    response = api.get(f"/v1/documents/{uuid.uuid4()}/url", headers=user.headers)
    assert response.status_code == 404
