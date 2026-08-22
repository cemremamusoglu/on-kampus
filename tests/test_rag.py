import unittest

from rag import FoundryLocalProvider, answer_question, chunk_text, lexical_retrieve, tokens


SOURCES = [
    {
        "id": 1,
        "title": "ÇAP Başvurusu",
        "category": "ÇAP",
        "source_url": "https://example.edu/cap",
        "effective_date": "2026-2027",
        "content": (
            "ÇAP öğrencinin ikinci bir programda eğitim almasını sağlar. "
            "Başvuru belirlenen akademik yarıyıllarda yapılır. "
            "Başvurular kontenjana göre değerlendirilir. "
            "ÇAP için genel not ortalamasının en az 2,72, yani 100 üzerinden en az 70 olması gerekir."
        ),
    },
    {"id": 2, "title": "Akademik Takvim", "category": "Takvim", "content": "Ders kayıtları 7 Eylül tarihinde başlar."},
    {
        "id": 3,
        "title": "Yandal Programı",
        "category": "Yandal",
        "content": "Yandal programında sertifika verilir. Yandal için ortalama en az 2,50 olmalıdır.",
    },
    {
        "id": 4,
        "title": "Erasmus Öğrenim Hareketliliği",
        "category": "Erasmus ve Değişim Programları",
        "content": "Erasmus süreci başvuru ve yabancı dil değerlendirmesi aşamalarından oluşur.",
    },
]


class RagTests(unittest.TestCase):
    def test_turkish_tokenization(self):
        self.assertIn("çap", tokens("ÇAP için nasıl başvurabilirim?"))
        self.assertIn("yandal", tokens("Yan dal hakkında bilgi almak istiyorum."))

    def test_chunking_keeps_content(self):
        text = "Birinci cümle. İkinci cümle. Üçüncü cümle."
        self.assertTrue(chunk_text(text, size=25))

    def test_retrieval_finds_relevant_source(self):
        results = lexical_retrieve("ÇAP başvurusu hangi yarıyılda?", SOURCES)
        self.assertEqual(results[0].source["id"], 1)

    def test_separate_yan_dal_spelling_finds_yandal_source(self):
        results = lexical_retrieve("Yan dal hakkında bilgi almak istiyorum", SOURCES)
        self.assertEqual(results[0].source["id"], 3)

    def test_term_registration_question_prefers_academic_calendar(self):
        result = answer_question("Dönem kaydı ne zaman yapılır?", SOURCES, FoundryLocalProvider())
        self.assertIn("7 Eylül", result["answer"])
        self.assertEqual(result["sources"][0]["id"], 2)

    def test_erasmus_question_stays_in_erasmus_sources(self):
        results = lexical_retrieve("Erasmus süreci nasıl ilerliyor?", SOURCES)
        self.assertEqual(results[0].source["id"], 4)

    def test_unsupported_procedure_does_not_use_unrelated_source(self):
        for question in (
            "Mazeret sınavına nasıl başvururum?",
            "Muafiyet ve intibak işlemleri ne zaman?",
            "Kaybolan öğrenci kimlik kartımı nasıl yenilerim?",
            "Kaydımı nasıl sildirebilirim?",
        ):
            with self.subTest(question=question):
                result = answer_question(question, SOURCES, FoundryLocalProvider())
                self.assertEqual(result["sources"], [])
                self.assertIn("güvenilir bir yanıt bulamadım", result["answer"])

    def test_specific_average_question_returns_exact_requirement(self):
        result = answer_question(
            "ÇAP için ortalama kaç olmalı?",
            SOURCES,
            FoundryLocalProvider(),
        )
        self.assertIn("2,72", result["answer"])
        self.assertIn("100 üzerinden en az 70", result["answer"])
        self.assertNotIn("[Kaynak", result["answer"])
        self.assertEqual([source["id"] for source in result["sources"]], [1])

    def test_general_question_includes_supporting_context(self):
        sources = [{
            "id": 3,
            "title": "Erasmus Süreci",
            "category": "Erasmus",
            "source_url": "https://example.edu/erasmus",
            "effective_date": "2026-2027",
            "content": (
                "Erasmus süreci başvuru, dil sınavı ve yerleştirme aşamalarından oluşur. "
                "Başvurular 2 Şubat ile 6 Mart 2026 arasında alınır. "
                "Lisans öğrencileri için genel not ortalaması en az 2,20 olmalıdır."
            ),
        }]
        result = answer_question("Erasmus süreci hakkında bilgi almak istiyorum", sources, FoundryLocalProvider())
        self.assertIn("2 Şubat", result["answer"])
        self.assertIn("2,20", result["answer"])


if __name__ == "__main__":
    unittest.main()
