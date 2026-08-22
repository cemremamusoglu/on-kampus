import tempfile
import unittest
from pathlib import Path

import db


class EmbeddingDatabaseTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.original_data_dir = db.DATA_DIR
        self.original_db_path = db.DB_PATH
        db.DATA_DIR = Path(self.temp_dir.name)
        db.DB_PATH = db.DATA_DIR / "test.db"
        db.init_db()

    def tearDown(self):
        db.DATA_DIR = self.original_data_dir
        db.DB_PATH = self.original_db_path
        self.temp_dir.cleanup()

    def test_embeddings_are_persisted_and_joined_to_source(self):
        source = db.add_source("Test Belgesi", "Test", "Yeterince uzun bir örnek belge içeriğidir.")
        count = db.replace_source_chunks(
            source["id"],
            ["Birinci parça", "İkinci parça"],
            [[0.1, 0.2], [0.3, 0.4]],
            "test-embedding",
            "fingerprint-1",
        )
        self.assertEqual(count, 2)
        self.assertEqual(
            db.indexed_source_fingerprint(source["id"], "test-embedding"),
            "fingerprint-1",
        )
        rows = db.list_indexed_chunks("test-embedding", [source["id"]])
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["embedding"], [0.1, 0.2])
        self.assertEqual(rows[0]["title"], "Test Belgesi")

    def test_source_delete_cascades_to_embeddings(self):
        source = db.add_source("Silinecek", "Test", "Silme testi için yeterince uzun bir içerik.")
        db.replace_source_chunks(
            source["id"], ["Parça"], [[0.5]], "test-embedding", "fingerprint-2"
        )
        self.assertTrue(db.delete_source(source["id"]))
        self.assertEqual(db.list_indexed_chunks("test-embedding"), [])


if __name__ == "__main__":
    unittest.main()
