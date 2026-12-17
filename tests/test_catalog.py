import unittest

from src.catalog import Catalog


class TestCatalog(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = Catalog.load()

    def test_matches_alias(self):
        item = self.catalog.search("عايز شاي")
        self.assertIsNotNone(item)
        self.assertEqual(item.sku, "TEA-250")

    def test_matches_with_definite_article(self):
        self.assertEqual(self.catalog.search("بكام المسحوق؟").sku, "DET-2KG")

    def test_matches_english_alias(self):
        self.assertEqual(self.catalog.search("do you have milk").sku, "MILK-1L")

    def test_unknown_returns_none(self):
        self.assertIsNone(self.catalog.search("عايز تليفزيون"))

    def test_suggestions_are_products(self):
        suggestions = self.catalog.suggestions("شاى")
        self.assertTrue(suggestions)
        self.assertEqual(suggestions[0].sku, "TEA-250")

    def test_menu_lists_every_item(self):
        menu = self.catalog.menu_text()
        for item in self.catalog.items:
            self.assertIn(item.name_ar, menu)

    def test_get_by_sku(self):
        self.assertEqual(self.catalog.get("RICE-1KG").name_ar, "رز مصري 1 كيلو")


if __name__ == "__main__":
    unittest.main()
