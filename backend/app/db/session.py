"""Process-wide Supabase client used by the repositories in app/db/supabase/.

The client is created with the service-role key, so it bypasses Row Level
Security; authorization is enforced in the API layer, never delegated to
PostgREST. Storage access lives in app/services/supabase_storage_service.py,
which wraps this client's `.storage` API rather than duplicating it here.
"""

from supabase import create_client, Client

from app.core.settings import settings


class SupabaseSession:
    """Holds the single Supabase client; tests monkeypatch `get_client`."""

    def __init__(self):
        self._url = settings.supabase_url
        self._key = settings.supabase_service_role_key
        self.client: Client = create_client(self._url, self._key)

    def get_client(self) -> Client:
        return self.client


supabase_session = SupabaseSession()
supabase = supabase_session.get_client()
