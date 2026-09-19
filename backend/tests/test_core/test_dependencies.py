"""Regression lock-in tests for the dev-mode auth bypass in
app/api/dependencies.py.

These exist specifically to pin down the security property that the bypass
in get_current_user_id is opt-in and OFF by default: an unauthenticated
request must be rejected unless `settings.dev_auth_bypass_enabled` has been
explicitly set to True.
"""

import pytest
from fastapi import HTTPException

from app.api.dependencies import DEFAULT_USER_ID, get_current_user_id
from app.core.settings import settings


class TestDevAuthBypassDefault:
    def test_flag_defaults_to_false(self):
        """The bypass flag itself must default to False."""
        assert settings.dev_auth_bypass_enabled is False

    @pytest.mark.asyncio
    async def test_unauthenticated_request_rejected_when_flag_disabled(self):
        """With the flag left at its default (False), an unauthenticated
        call must raise 401 rather than silently resolving to a default
        user."""
        assert settings.dev_auth_bypass_enabled is False

        with pytest.raises(HTTPException) as exc_info:
            await get_current_user_id(authorization=None)

        assert exc_info.value.status_code == 401

    @pytest.mark.asyncio
    async def test_unauthenticated_request_allowed_when_flag_explicitly_enabled(
        self, monkeypatch
    ):
        """Sanity check that the opt-in mechanism itself still works when a
        developer deliberately turns it on locally."""
        monkeypatch.setattr(settings, "dev_auth_bypass_enabled", True)

        user_id = await get_current_user_id(authorization=None)

        assert user_id == DEFAULT_USER_ID
