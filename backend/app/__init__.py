"""EcoLoop backend package.

Layout: ``api`` (FastAPI routers and request/response schemas), ``services``
(business logic), ``db`` (SQLAlchemy models and Supabase repositories),
``models`` (Pydantic row models) and ``core`` (settings, security, shared
helpers). The API layer never talks to storage directly; it goes through a
service so the Replicate/Supabase integrations stay swappable.
"""
