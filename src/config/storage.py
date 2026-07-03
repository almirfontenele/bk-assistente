"""Cloud Storage client initialisation.

Supports two modes:

* **Local** – when ``GCLOUD_STORAGE_EMULATOR_HOST`` is set the client is
  pointed at the local Storage emulator (e.g. ``fake-gcs-server``).
* **Cloud** – otherwise the client uses Application Default Credentials (ADC).

Call :func:`get_storage_bucket` to obtain the configured ``Bucket`` object.
"""

from __future__ import annotations

import logging
import os
import threading
from typing import Optional

from google.auth.credentials import AnonymousCredentials
from google.cloud import storage
from google.cloud.storage import Bucket, Client

logger = logging.getLogger(__name__)

_client: Optional[Client] = None
_bucket: Optional[Bucket] = None
# RLock, not Lock: get_storage_bucket() acquires this lock and then calls
# get_storage_client(), which acquires it again on the same thread when the
# client isn't cached yet. A plain Lock would deadlock on that re-entry.
_init_lock = threading.RLock()


def get_storage_client() -> Client:
    """Return a cached :class:`google.cloud.storage.Client` instance.

    Thread-safety
    -------------
    A :class:`threading.Lock` with double-checked locking guards client
    initialisation so that concurrent requests in a multi-threaded uvicorn
    worker cannot race and create multiple GCS Client instances.
    """
    global _client
    if _client is not None:
        return _client

    with _init_lock:
        # Double-checked locking: re-check inside the lock.
        if _client is not None:
            return _client

        project_id = os.getenv("GOOGLE_CLOUD_PROJECT", "local-dev-project")
        emulator_host = os.getenv("GCLOUD_STORAGE_EMULATOR_HOST")

        if emulator_host:
            logger.info("Storage: connecting to LOCAL emulator at %s", emulator_host)
            # Pass the endpoint via client_options only — do NOT mutate os.environ
            # as a side effect, since that can affect other libraries loaded in the
            # same process. Anonymous credentials skip the ADC / metadata-server
            # lookup, which the emulator does not need anyway.
            _client = storage.Client(
                project=project_id,
                credentials=AnonymousCredentials(),
                client_options={"api_endpoint": emulator_host},
            )
        else:
            cred_path = os.getenv("GOOGLE_APPLICATION_CREDENTIALS")
            if cred_path:
                logger.info("Storage: using service-account credentials from %s", cred_path)
            else:
                logger.info("Storage: using Application Default Credentials (ADC)")
            _client = storage.Client(project=project_id)

    return _client


def get_storage_bucket() -> Bucket:
    """Return the configured :class:`google.cloud.storage.Bucket` instance.

    Uses the same double-checked locking pattern as :func:`get_storage_client`
    to be safe under concurrent uvicorn workers.
    """
    global _bucket
    if _bucket is not None:
        return _bucket

    with _init_lock:
        if _bucket is not None:
            return _bucket
        bucket_name = os.getenv("GOOGLE_CLOUD_BUCKET", "local-dev-bucket")
        _bucket = get_storage_client().bucket(bucket_name)

    return _bucket


__all__ = ["get_storage_client", "get_storage_bucket"]
