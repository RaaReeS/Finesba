"""Esquemas de entrada y salida de los endpoints de cuenta."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Theme = Literal["system", "light", "dark"]
OrgRole = Literal["owner", "admin", "member", "viewer"]


class _Strict(BaseModel):
    # Rechaza campos desconocidos: evita que un cliente intente modificar
    # columnas que no le corresponden (asignación masiva).
    model_config = ConfigDict(extra="forbid")


class OrganizationOut(BaseModel):
    id: uuid.UUID
    name: str
    role: OrgRole
    is_personal: bool
    # Modo demostración: datos ficticios que se borran al caducar.
    is_demo: bool = False
    demo_expires_at: datetime | None = None


class ProfileOut(BaseModel):
    full_name: str | None
    default_organization_id: uuid.UUID | None


class SettingsOut(BaseModel):
    theme: Theme
    locale: str
    currency: str
    email_notifications: bool
    ai_provider: str


class MeOut(BaseModel):
    id: uuid.UUID
    email: str | None
    profile: ProfileOut
    settings: SettingsOut
    organizations: list[OrganizationOut]


class ProfileUpdate(_Strict):
    full_name: str | None = Field(default=None, max_length=120)

    @field_validator("full_name")
    @classmethod
    def _clean(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = " ".join(value.split())
        return value or None


class SettingsUpdate(_Strict):
    theme: Theme | None = None
    email_notifications: bool | None = None


class AccountDeletion(_Strict):
    # Confirmación explícita escrita por el usuario, para evitar borrados accidentales.
    confirmation: Literal["ELIMINAR"]


class AuditEntryOut(BaseModel):
    action: str
    created_at: datetime
