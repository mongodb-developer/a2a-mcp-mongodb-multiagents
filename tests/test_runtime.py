import asyncio
import importlib.util
import os
import sys
import types
import unittest
from pathlib import Path


class RuntimeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("MONGODB_URI", "mongodb://example/test")

        fastmcp = types.ModuleType("fastmcp")
        class FastMCP:
            def __init__(self, *args, **kwargs):
                self.tools = []
            def tool(self, fn):
                self.tools.append(fn)
                return fn
            def run(self, *args, **kwargs):
                return None
        fastmcp.FastMCP = FastMCP
        sys.modules["fastmcp"] = fastmcp

        dotenv = types.ModuleType("dotenv")
        dotenv.load_dotenv = lambda *args, **kwargs: None
        sys.modules["dotenv"] = dotenv

        pydantic = types.ModuleType("pydantic")
        class BaseModel:
            def __init__(self, **kwargs):
                for k, v in kwargs.items():
                    setattr(self, k, v)
        pydantic.BaseModel = BaseModel
        pydantic.Field = lambda default=None, **kw: default
        pydantic.BeforeValidator = lambda fn: fn
        sys.modules["pydantic"] = pydantic

        pymongo = types.ModuleType("pymongo")
        class AsyncMongoClient:
            def __init__(self, *a, **kw): pass
            def __getitem__(self, name): return {}
            def close(self): pass
        pymongo.AsyncMongoClient = AsyncMongoClient
        pymongo.ReturnDocument = types.SimpleNamespace(AFTER="after", BEFORE="before")
        sys.modules["pymongo"] = pymongo

        pymongo_async_db = types.ModuleType("pymongo.asynchronous.database")
        class AsyncDatabase: pass
        pymongo_async_db.AsyncDatabase = AsyncDatabase
        sys.modules["pymongo.asynchronous"] = types.ModuleType("pymongo.asynchronous")
        sys.modules["pymongo.asynchronous.database"] = pymongo_async_db

        bson = types.ModuleType("bson")
        class ObjectId:
            def __init__(self, oid=None): self._id = oid or "fake"
            def __str__(self): return str(self._id)
        bson.ObjectId = ObjectId
        sys.modules["bson"] = bson

        target = Path(__file__).resolve().parents[1] / "mcp" / "main.py"
        spec = importlib.util.spec_from_file_location("a2a_mcp_main", target)
        cls.mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.mod)

    def test_connect_sets_client_and_db(self):
        called = {"setup": False}

        class FakeClient:
            def __init__(self, *args, **kwargs):
                pass
            def __getitem__(self, name):
                return {"name": name}
            def close(self):
                return None

        async def fake_setup():
            called["setup"] = True

        self.mod.AsyncMongoClient = FakeClient
        self.mod.setup_initial_data_if_needed = fake_setup
        self.mod.mongo_client = None
        self.mod.db = None

        asyncio.run(self.mod.connect_to_mongo())
        self.assertIsNotNone(self.mod.mongo_client)
        self.assertEqual(self.mod.db["name"], self.mod.DATABASE_NAME)
        self.assertTrue(called["setup"])


if __name__ == "__main__":
    unittest.main()
