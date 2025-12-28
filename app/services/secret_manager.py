"""
Google Cloud Secret Manager service.

Handles secure retrieval of secrets like API keys.
"""

from functools import lru_cache
from google.cloud import secretmanager

from app.config import get_config
from app.utils import get_logger

logger = get_logger(__name__)


class SecretManagerService:
    """
    Service for accessing GCP Secret Manager.
    
    Caches secrets to minimize API calls.
    """
    
    def __init__(self):
        """Initialize Secret Manager client."""
        config = get_config()
        self._project_id = config.gcp.project_id
        self._client = secretmanager.SecretManagerServiceClient()
    
    def get_secret(self, secret_name: str, version: str = "latest") -> str:
        """
        Retrieve a secret value from Secret Manager.
        
        Args:
            secret_name: Name of the secret.
            version: Secret version, defaults to "latest".
        
        Returns:
            Secret value as string.
        
        Raises:
            Exception: If secret cannot be accessed.
        """
        return _get_cached_secret(self._project_id, secret_name, version)


@lru_cache(maxsize=32)
def _get_cached_secret(project_id: str, secret_name: str, version: str) -> str:
    """
    Cached secret retrieval.
    
    Using module-level function for lru_cache compatibility.
    """
    client = secretmanager.SecretManagerServiceClient()
    
    name = f"projects/{project_id}/secrets/{secret_name}/versions/{version}"
    
    logger.info("Retrieving secret from Secret Manager", secret_name=secret_name)
    
    response = client.access_secret_version(request={"name": name})
    secret_value = response.payload.data.decode("UTF-8")
    
    logger.info("Secret retrieved successfully", secret_name=secret_name)
    
    return secret_value

