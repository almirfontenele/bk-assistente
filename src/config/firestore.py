"""Firestore client initialisation.

Supports two modes, selected automatically from environment variables:

* **Local** – when ``FIRESTORE_EMULATOR_HOST`` is set, the Firebase Admin SDK
  connects to the local Firestore emulator.
* **Cloud** – when the variable is absent, the SDK uses Application Default
  Credentials (ADC) to connect to real Cloud Firestore.

Call :func:`get_firestore_client` to obtain a ready-to-use ``firestore.Client``.

Thread-safety
-------------
A :class:`threading.Lock` guards Firebase app initialisation so that
concurrent requests in a multi-threaded server (e.g. uvicorn with multiple
workers) cannot trigger a duplicate-init race.
"""

from __future__ import annotations

import logging
import os
import threading
from typing import Optional

import firebase_admin
from firebase_admin import credentials, firestore
from google.auth.credentials import AnonymousCredentials
from google.cloud.firestore import Client

logger = logging.getLogger(__name__)

_app: Optional[firebase_admin.App] = None
_init_lock = threading.Lock()


class _EmulatorCredentials(credentials.Base):
    """Firebase Admin credential that skips ADC entirely.

    ``firebase_admin.initialize_app(options=...)`` without an explicit
    ``credential`` still defaults internally to ``ApplicationDefault()``,
    which triggers a real ADC/metadata-server lookup even when talking to
    the local emulator. Supplying this credential instead makes the SDK use
    anonymous, unauthenticated calls, which is what the emulator expects.
    """

    def get_credential(self) -> AnonymousCredentials:
        return AnonymousCredentials()


def _init_firebase_app() -> firebase_admin.App:
    """Initialise the Firebase Admin SDK app (thread-safe, idempotent)."""
    global _app
    if _app is not None:
        return _app

    with _init_lock:
        # Double-checked locking: re-check inside the lock.
        if _app is not None:
            return _app

        project_id = os.getenv("GOOGLE_CLOUD_PROJECT", "local-dev-project")

        if os.getenv("FIRESTORE_EMULATOR_HOST"):
            logger.info(
                "Firestore: connecting to LOCAL emulator at %s",
                os.environ["FIRESTORE_EMULATOR_HOST"],
            )
            # Emulator does not validate credentials — use an anonymous
            # credential so the SDK skips any ADC / metadata-server lookup.
            cred = _EmulatorCredentials()
        else:
            cred_path = os.getenv("GOOGLE_APPLICATION_CREDENTIALS")
            if cred_path:
                logger.info("Firestore: using service-account credentials from %s", cred_path)
                cred = credentials.Certificate(cred_path)
            else:
                logger.info("Firestore: using Application Default Credentials (ADC)")
                cred = credentials.ApplicationDefault()

        # Guard against duplicate initialisation across module reloads.
        try:
            _app = firebase_admin.get_app()
        except ValueError:
            _app = firebase_admin.initialize_app(cred, {"projectId": project_id})

    return _app


def get_firestore_client() -> Client:
    """Return an initialised Firestore client.

    The underlying Firebase app is initialised at most once, protected by a
    threading lock, and the resulting :class:`~google.cloud.firestore.Client`
    is returned on every subsequent call.
    """
    _init_firebase_app()
    return firestore.client()


__all__ = ["get_firestore_client"]
