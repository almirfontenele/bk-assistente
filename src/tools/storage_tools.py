"""Tool definitions for the Storage sub-agent.

Each entry follows the Anthropic tool-use schema and maps 1-to-1 to a method
in :class:`~src.agents.storage_subagent.StorageSubagent`.
"""

from __future__ import annotations

from typing import Any, Dict, List

STORAGE_TOOLS: List[Dict[str, Any]] = [
    {
        "name": "list_files",
        "description": (
            "List files (blobs) stored in Cloud Storage. "
            "Optionally filter by a path prefix such as 'uploads/' or 'reports/2024/'."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "prefix": {
                    "type": "string",
                    "description": "Path prefix to filter results. Omit to list all files.",
                    "default": "",
                },
                "limit": {
                    "type": "integer",
                    "description": "Maximum number of files to return.",
                    "default": 50,
                },
            },
            "required": [],
        },
    },
    {
        "name": "get_file_metadata",
        "description": "Retrieve metadata (size, content-type, last-updated) for a specific file.",
        "input_schema": {
            "type": "object",
            "properties": {
                "filename": {
                    "type": "string",
                    "description": "Full blob path within the bucket (e.g. 'reports/report.pdf').",
                },
            },
            "required": ["filename"],
        },
    },
    {
        "name": "get_signed_url",
        "description": (
            "Generate a time-limited signed URL to download a private file. "
            "The URL is valid for the specified number of hours (1–168)."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "filename": {
                    "type": "string",
                    "description": "Blob path within the bucket.",
                },
                "expiration_hours": {
                    "type": "integer",
                    "description": "Hours until the signed URL expires (1–168).",
                    "default": 1,
                },
            },
            "required": ["filename"],
        },
    },
    {
        "name": "delete_file",
        "description": "Permanently delete a file from Cloud Storage.",
        "input_schema": {
            "type": "object",
            "properties": {
                "filename": {
                    "type": "string",
                    "description": "Blob path of the file to delete.",
                },
            },
            "required": ["filename"],
        },
    },
    {
        "name": "copy_file",
        "description": "Copy a file from one path to another within the same Cloud Storage bucket.",
        "input_schema": {
            "type": "object",
            "properties": {
                "source": {
                    "type": "string",
                    "description": "Source blob path.",
                },
                "destination": {
                    "type": "string",
                    "description": "Destination blob path.",
                },
            },
            "required": ["source", "destination"],
        },
    },
]

__all__ = ["STORAGE_TOOLS"]
