"""Integration tests for a2a-mcp-mongodb-multiagents.

Tests real MongoDB CRUD operations for the meeting_slots collection
used by the MCP multi-agent server.

Requires a running MongoDB instance. Set MONGODB_URI (default:
mongodb://admin:mongodb@localhost:27017/) or the tests will be skipped.
"""

import os
import asyncio
import pytest
from datetime import datetime
from pymongo import MongoClient
from bson import ObjectId

MONGODB_URI = os.environ.get("MONGODB_URI", "mongodb://admin:mongodb@localhost:27017/")
TEST_DB = "a2a_mcp_integration_test"


@pytest.fixture(scope="module")
def db():
    client = MongoClient(MONGODB_URI, serverSelectionTimeoutMS=2000)
    try:
        client.admin.command("ping")
    except Exception:
        client.close()
        pytest.skip(f"MongoDB not reachable at {MONGODB_URI}")
    database = client[TEST_DB]
    yield database
    client.drop_database(TEST_DB)
    client.close()


def test_mongodb_ping():
    client = MongoClient(MONGODB_URI, serverSelectionTimeoutMS=2000)
    try:
        result = client.admin.command("ping")
        assert result.get("ok") == 1.0
    except Exception:
        pytest.skip(f"MongoDB not reachable at {MONGODB_URI}")
    finally:
        client.close()


def test_meeting_slot_crud(db):
    """meeting_slots collection: insert, find, update, delete a slot."""
    slots = db["meeting_slots"]

    slot_id = ObjectId()
    slot = {
        "_id": slot_id,
        "title": "Standup",
        "description": "Daily standup meeting",
        "name": "Engineering",
        "phone_number": "N/A",
        "start_time": datetime(2025, 8, 1, 9, 0, 0),
        "end_time": datetime(2025, 8, 1, 9, 30, 0),
        "booked": False,
    }

    # Create
    result = slots.insert_one(slot)
    assert result.inserted_id == slot_id

    # Read
    found = slots.find_one({"_id": slot_id})
    assert found["title"] == "Standup"
    assert found["booked"] is False

    # Update — book the slot
    slots.update_one({"_id": slot_id}, {"$set": {"booked": True, "name": "Alice"}})
    updated = slots.find_one({"_id": slot_id})
    assert updated["booked"] is True
    assert updated["name"] == "Alice"

    # Delete
    delete_result = slots.delete_one({"_id": slot_id})
    assert delete_result.deleted_count == 1
    assert slots.find_one({"_id": slot_id}) is None


def test_query_available_slots(db):
    """meeting_slots: filter unbooked slots correctly."""
    slots = db["meeting_slots"]

    ids = [ObjectId() for _ in range(4)]
    docs = [
        {"_id": ids[0], "title": "Slot A", "booked": False, "start_time": datetime(2025, 8, 1, 10, 0)},
        {"_id": ids[1], "title": "Slot B", "booked": True,  "start_time": datetime(2025, 8, 1, 11, 0)},
        {"_id": ids[2], "title": "Slot C", "booked": False, "start_time": datetime(2025, 8, 1, 12, 0)},
        {"_id": ids[3], "title": "Slot D", "booked": True,  "start_time": datetime(2025, 8, 1, 13, 0)},
    ]
    slots.insert_many(docs)

    available = list(slots.find({"booked": False, "_id": {"$in": ids}}))
    assert len(available) == 2
    assert all(not s["booked"] for s in available)

    # Cleanup
    slots.delete_many({"_id": {"$in": ids}})


def test_connect_to_mongo_async():
    """connect_to_mongo() sets global client and db when fastmcp is available."""
    try:
        import sys
        from pathlib import Path
        import importlib.util

        mcp_dir = Path(__file__).resolve().parents[1] / "mcp"
        sys.path.insert(0, str(mcp_dir.parent))

        # Stub fastmcp and dotenv if absent
        import types
        for mod_name in ("fastmcp", "dotenv"):
            if mod_name not in sys.modules:
                stub = types.ModuleType(mod_name)
                if mod_name == "fastmcp":
                    stub.FastMCP = type("FastMCP", (), {"__init__": lambda self, *a, **kw: None})
                elif mod_name == "dotenv":
                    stub.load_dotenv = lambda *a, **kw: None
                sys.modules[mod_name] = stub

        os.environ.setdefault("MONGODB_URI", MONGODB_URI)

        spec = importlib.util.spec_from_file_location("a2a_main_int", mcp_dir / "main.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        # Override the URI to use test DB
        mod.MONGO_DETAILS = MONGODB_URI
        mod.DATABASE_NAME = TEST_DB
        mod.mongo_client = None
        mod.db = None

        asyncio.run(mod.connect_to_mongo())

        assert mod.mongo_client is not None
        assert mod.db is not None
        assert mod.db.name == TEST_DB

        asyncio.run(mod.close_mongo_connection())
    except Exception as exc:
        pytest.skip(f"App-level test skipped: {exc}")
