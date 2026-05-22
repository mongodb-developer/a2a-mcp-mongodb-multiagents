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
