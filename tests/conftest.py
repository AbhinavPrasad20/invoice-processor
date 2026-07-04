import pytest
from fastapi.testclient import TestClient
from unittest.mock import MagicMock, patch


@pytest.fixture(scope="session")
def mock_settings(monkeypatch_session=None):
    """Patch all external service credentials for unit tests."""
    return {
        "app_secret_key": "test-secret",
        "supabase_url": "https://test.supabase.co",
        "supabase_anon_key": "test-anon-key",
        "supabase_service_role_key": "test-service-key",
        "r2_endpoint_url": "https://test.r2.cloudflarestorage.com",
        "r2_access_key_id": "test-key",
        "r2_secret_access_key": "test-secret-key",
        "anthropic_api_key": "sk-ant-test",
        "d365_tenant_id": "test-tenant",
        "d365_client_id": "test-client",
        "d365_client_secret": "test-secret",
        "d365_resource_url": "https://test.crm.dynamics.com",
    }


@pytest.fixture
def client(mock_settings):
    with patch("app.config.get_settings") as mock_get:
        from app.config import Settings
        mock_get.return_value = Settings.model_construct(**mock_settings)
        from app.main import create_app
        app = create_app()
        with TestClient(app) as c:
            yield c
