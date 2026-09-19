"""Base classes for the three-schemas-per-table convention.

Every table gets `X` (row as read), `XInsert` and `XUpdate`. The split exists
because the same column has different requirements depending on direction:
NOT NULL columns are required when reading a row back, but columns with a
database default (id, created_at, status, ...) must be omittable on insert,
and everything must be optional for a partial update. Repositories send the
Insert/Update variants with `model_dump(exclude_none=True, mode="json")`, so
an unset field is simply not sent and the database default (or the existing
value) applies.
"""

from pydantic import BaseModel


class CustomModel(BaseModel):
    """Base for read models: mirrors a full table row (NOT NULL columns required)."""


class CustomModelInsert(CustomModel):
    """Base for insert payloads: columns with a DB default are optional."""


class CustomModelUpdate(CustomModel):
    """Base for PATCH-style updates: every field optional; only set ones are sent."""
