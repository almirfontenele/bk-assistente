"""Tool definitions for the Firestore sub-agent.

Each entry follows the Anthropic tool-use schema and maps 1-to-1 to a method
in :class:`~src.agents.firestore_subagent.FirestoreSubagent`.
"""

from __future__ import annotations

from typing import Any, Dict, List

FIRESTORE_TOOLS: List[Dict[str, Any]] = [
    {
        "name": "query_documents",
        "description": (
            "Query documents in any Firestore collection with optional field filters. "
            "Returns a list of matching documents."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "collection": {
                    "type": "string",
                    "description": "Firestore collection name (e.g. 'users', 'products', 'orders').",
                },
                "field": {
                    "type": "string",
                    "description": "Document field to filter on (e.g. 'status', 'email').",
                },
                "operator": {
                    "type": "string",
                    "enum": ["==", "<", ">", "<=", ">=", "!=", "in", "not-in", "array-contains"],
                    "description": "Comparison operator.",
                    "default": "==",
                },
                "value": {
                    "description": "Value to compare the field against.",
                },
                "limit": {
                    "type": "integer",
                    "description": "Maximum number of results to return.",
                    "default": 20,
                },
            },
            "required": ["collection"],
        },
    },
    {
        "name": "get_document",
        "description": "Retrieve a single document from a Firestore collection by its ID.",
        "input_schema": {
            "type": "object",
            "properties": {
                "collection": {
                    "type": "string",
                    "description": "Collection name.",
                },
                "document_id": {
                    "type": "string",
                    "description": "Unique document identifier.",
                },
            },
            "required": ["collection", "document_id"],
        },
    },
    {
        "name": "create_document",
        "description": (
            "Create a new document in a Firestore collection. "
            "A random UUID is generated if no document_id is provided."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "collection": {
                    "type": "string",
                    "description": "Collection name.",
                },
                "document_id": {
                    "type": "string",
                    "description": "Optional explicit document ID. Omit to auto-generate.",
                },
                "data": {
                    "type": "object",
                    "description": "Document payload as a JSON object.",
                },
            },
            "required": ["collection", "data"],
        },
    },
    {
        "name": "update_document",
        "description": "Merge-update an existing Firestore document (preserves unmentioned fields).",
        "input_schema": {
            "type": "object",
            "properties": {
                "collection": {
                    "type": "string",
                    "description": "Collection name.",
                },
                "document_id": {
                    "type": "string",
                    "description": "ID of the document to update.",
                },
                "data": {
                    "type": "object",
                    "description": "Fields to update or add.",
                },
            },
            "required": ["collection", "document_id", "data"],
        },
    },
    {
        "name": "delete_document",
        "description": "Permanently delete a document from a Firestore collection.",
        "input_schema": {
            "type": "object",
            "properties": {
                "collection": {
                    "type": "string",
                    "description": "Collection name.",
                },
                "document_id": {
                    "type": "string",
                    "description": "ID of the document to delete.",
                },
            },
            "required": ["collection", "document_id"],
        },
    },
    {
        "name": "list_collections",
        "description": "List all top-level Firestore collection names available in the database.",
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": [],
        },
    },
]

__all__ = ["FIRESTORE_TOOLS"]
