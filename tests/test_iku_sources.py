import unittest

from iku_sources import (
    IKUHTMLParser,
    _clean_text,
    canonicalize_url,
    classify_category,
    infer_effective_date,
    is_official_url,
)


class IKUSourceTests(unittest.TestCase):
    def test_only_official_iku_domains_are_allowed(self):
        self.assertTrue(is_official_url("https://oidb.iku.edu.tr/tr/belge-islemleri"))
        self.assertTrue(is_official_url("https://iku.edu.tr/tr"))
        self.assertFalse(is_official_url("https://iku.edu.tr.example.com/tr"))
        self.assertFalse(is_official_url("https://example.com/?next=iku.edu.tr"))

    def test_canonical_url_removes_index_php_fragment_and_query(self):
        canonical = canonicalize_url(
            "http://www.iku.edu.tr/index.php/tr/akademik-takvim?x=1#bahar"
        )
        self.assertEqual(canonical, "https://www.iku.edu.tr/tr/akademik-takvim")

    def test_html_parser_prefers_main_content(self):
        parser = IKUHTMLParser("https://www.iku.edu.tr/tr/ornek")
        parser.feed(
            "<html><head><title>Örnek | İKÜ</title></head><body>"
            "<header>Gereksiz menü</header><div id='main-content'>"
            "<h1>Öğrenci Belgesi</h1><p>Belge ÖBYS üzerinden alınır.</p>"
            "</div><footer>Gereksiz alt bilgi</footer></body></html>"
        )
        main = _clean_text(parser.main_parts)
        self.assertIn("Öğrenci Belgesi", main)
        self.assertNotIn("Gereksiz menü", main)

    def test_turkish_category_classification(self):
        self.assertEqual(
            classify_category("Belge İşlemleri", "https://oidb.iku.edu.tr/tr/belge-islemleri"),
            "Belge İşlemleri",
        )
        self.assertEqual(
            classify_category("Çift Anadal ve Yandal", "https://oidb.iku.edu.tr/tr/cap-yandal"),
            "ÇAP ve Yandal",
        )

    def test_effective_academic_period_is_detected(self):
        self.assertEqual(
            infer_effective_date("2026-2027 Akademik Takvim", "https://iku.edu.tr/tr/takvim", ""),
            "2026-2027",
        )


if __name__ == "__main__":
    unittest.main()
