import unittest

from rag import chunk_text, lexical_retrieve, tokens


SOURCES = [
    {"id": 1, "title": "ÇAP Başvurusu", "category": "ÇAP", "content": "ÇAP başvurusu üçüncü yarıyılın başında yapılabilir."},
    {"id": 2, "title": "Akademik Takvim", "category": "Takvim", "content": "Ders kayıtları 7 Eylül tarihinde başlar."},
]


class RagTests(unittest.TestCase):
    def test_turkish_tokenization(self):
        self.assertIn("çap", tokens("ÇAP için nasıl başvurabilirim?"))

    def test_chunking_keeps_content(self):
        text = "Birinci cümle. İkinci cümle. Üçüncü cümle."
        self.assertTrue(chunk_text(text, size=25))

    def test_retrieval_finds_relevant_source(self):
        results = lexical_retrieve("ÇAP başvurusu hangi yarıyılda?", SOURCES)
        self.assertEqual(results[0].source["id"], 1)


if __name__ == "__main__":
    unittest.main()

