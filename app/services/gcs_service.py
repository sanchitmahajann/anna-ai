"""
Google Cloud Storage service module.

Handles all GCS operations including upload, download, and URL generation.
"""

import os
from datetime import timedelta
from typing import Optional
from google.cloud import storage
from google.cloud.storage import Blob

from app.config import get_config
from app.utils import get_logger

logger = get_logger(__name__)


class GCSService:
    """
    Service for Google Cloud Storage operations.
    
    Manages image uploads and generates accessible URLs.
    """
    
    def __init__(self, bucket_name: Optional[str] = None):
        """
        Initialize GCS service.
        
        Args:
            bucket_name: Override bucket name, defaults to config value.
        """
        config = get_config()
        self._bucket_name = bucket_name or config.gcp.bucket_name
        self._client = storage.Client(project=config.gcp.project_id)
        self._bucket = self._client.bucket(self._bucket_name)
    
    def upload_file(
        self,
        local_path: str,
        destination_blob_name: str,
        content_type: Optional[str] = None
    ) -> str:
        """
        Upload a file to GCS.
        
        Args:
            local_path: Path to local file.
            destination_blob_name: Target path in bucket.
            content_type: MIME type of the file.
        
        Returns:
            GCS URI (gs://bucket/path).
        """
        blob = self._bucket.blob(destination_blob_name)
        
        if content_type:
            blob.content_type = content_type
        
        blob.upload_from_filename(local_path)
        
        logger.info(
            "File uploaded to GCS",
            bucket=self._bucket_name,
            blob_name=destination_blob_name,
            content_type=content_type,
        )
        
        return f"gs://{self._bucket_name}/{destination_blob_name}"
    
    def upload_bytes(
        self,
        content: bytes,
        destination_blob_name: str,
        content_type: Optional[str] = None
    ) -> str:
        """
        Upload bytes directly to GCS.
        
        Args:
            content: Raw bytes to upload.
            destination_blob_name: Target path in bucket.
            content_type: MIME type of the file.
        
        Returns:
            GCS URI (gs://bucket/path).
        """
        blob = self._bucket.blob(destination_blob_name)
        
        if content_type:
            blob.content_type = content_type
        
        blob.upload_from_string(content, content_type=content_type)
        
        logger.info(
            "Bytes uploaded to GCS",
            bucket=self._bucket_name,
            blob_name=destination_blob_name,
            size_bytes=len(content),
        )
        
        return f"gs://{self._bucket_name}/{destination_blob_name}"
    
    def generate_signed_url(
        self,
        blob_name: str,
        expiration_hours: int = 24
    ) -> str:
        """
        Generate a signed URL for temporary access.
        
        Uses IAM signBlob for Cloud Run compatibility (compute credentials
        don't have private keys, so we use the IAM API to sign).
        
        Args:
            blob_name: Path to blob in bucket.
            expiration_hours: URL validity duration.
        
        Returns:
            Signed URL string.
        """
        from google.auth import default
        from google.auth.transport import requests
        
        blob = self._bucket.blob(blob_name)
        
        # Get the service account email from default credentials
        credentials, project = default()
        
        # For Cloud Run, use the service account email with IAM signing
        if hasattr(credentials, 'service_account_email'):
            service_account_email = credentials.service_account_email
        else:
            # Fallback: get from metadata server
            import google.auth.compute_engine
            service_account_email = google.auth.compute_engine.IDTokenCredentials._get_id_token_from_metadata_server
            # Use a simpler approach - just return public URL
            logger.warning("Using public URL fallback - signed URL not available")
            return self.get_public_url(blob_name)
        
        # Refresh credentials to ensure they're valid
        auth_request = requests.Request()
        credentials.refresh(auth_request)
        
        url = blob.generate_signed_url(
            version="v4",
            expiration=timedelta(hours=expiration_hours),
            method="GET",
            service_account_email=service_account_email,
            access_token=credentials.token,
        )
        
        logger.info(
            "Generated signed URL",
            blob_name=blob_name,
            expiration_hours=expiration_hours,
        )
        
        return url
    
    def get_public_url(self, blob_name: str) -> str:
        """
        Get public URL for a blob.
        
        Note: Requires bucket/blob to have public access enabled.
        
        Args:
            blob_name: Path to blob in bucket.
        
        Returns:
            Public URL string.
        """
        return f"https://storage.googleapis.com/{self._bucket_name}/{blob_name}"
    
    def download_to_file(self, blob_name: str, local_path: str) -> str:
        """
        Download a blob to local file.
        
        Args:
            blob_name: Path to blob in bucket.
            local_path: Target local file path.
        
        Returns:
            Local file path.
        """
        blob = self._bucket.blob(blob_name)
        blob.download_to_filename(local_path)
        
        logger.info(
            "File downloaded from GCS",
            blob_name=blob_name,
            local_path=local_path,
        )
        
        return local_path
    
    def delete_blob(self, blob_name: str) -> bool:
        """
        Delete a blob from GCS.
        
        Args:
            blob_name: Path to blob in bucket.
        
        Returns:
            True if deleted, False if not found.
        """
        blob = self._bucket.blob(blob_name)
        
        try:
            blob.delete()
            logger.info("Blob deleted", blob_name=blob_name)
            return True
        except Exception as e:
            logger.warning("Failed to delete blob", blob_name=blob_name, error=str(e))
            return False
    
    def blob_exists(self, blob_name: str) -> bool:
        """Check if a blob exists in the bucket."""
        blob = self._bucket.blob(blob_name)
        return blob.exists()

