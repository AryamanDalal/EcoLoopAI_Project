"""Aggregates every v1 endpoint router under one ``APIRouter``.

Each endpoint module owns its own ``prefix`` and ``tags`` so the OpenAPI
grouping is defined next to the routes; this module only mounts them. The
``/api/v1`` prefix itself is applied in ``app.main``.
"""

from fastapi import APIRouter

from app.api.v1.endpoints import (
    admin,
    auth,
    clip,
    contact,
    images,
    lora,
    ratings,
    sse,
    uploads,
    users,
    webhooks,
)

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(contact.router)
api_router.include_router(images.router)
api_router.include_router(uploads.router)
api_router.include_router(clip.router)
api_router.include_router(lora.router)
api_router.include_router(ratings.router)
api_router.include_router(webhooks.router)
api_router.include_router(sse.router)
api_router.include_router(users.router)
api_router.include_router(admin.router)
