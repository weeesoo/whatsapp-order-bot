import unittest

from src.arabic import contains_any, format_money, normalize, parse_quantity, to_western_digits


class TestDigits(unittest.TestCase):
    def test_arabic_indic_digits(self):
        self.assertEqual(to_western_digits("٢ شاي و٣ سكر"), "2 شاي و3 سكر")

    def test_extended_arabic_digits(self):
        self.assertEqual(to_western_digits("۱۲۳"), "123")


class TestNormalize(unittest.TestCase):
    def test_unifies_alef_and_ya(self):
        self.assertEqual(normalize("أحمد"), normalize("احمد"))
        self.assertEqual(normalize("على"), normalize("علي"))

    def test_ta_marbuta_becomes_ha(self):
        self.assertEqual(normalize("عمارة"), "عماره")

    def test_removes_diacritics_and_tatweel(self):
        self.assertEqual(normalize("شـــاي"), "شاي")
        self.assertEqual(normalize("مُحَمَّد"), "محمد")

    def test_strips_punctuation(self):
        self.assertEqual(normalize("بكام؟!"), "بكام")

    def test_latin_lowercased(self):
        self.assertEqual(normalize("Tea"), "tea")


class TestQuantities(unittest.TestCase):
    def test_digits(self):
        self.assertEqual(parse_quantity("عايز 2"), 2.0)

    def test_arabic_digits(self):
        self.assertEqual(parse_quantity("٣"), 3.0)

    def test_number_word(self):
        self.assertEqual(parse_quantity("اتنين"), 2.0)

    def test_number_word_in_sentence(self):
        self.assertEqual(parse_quantity("هات تلاتة كمان"), 3.0)

    def test_half_kilo(self):
        self.assertEqual(parse_quantity("نص كيلو"), 0.5)

    def test_no_number(self):
        self.assertIsNone(parse_quantity("شاي"))


class TestHelpers(unittest.TestCase):
    def test_contains_any_whole_word(self):
        self.assertTrue(contains_any("عايز خلاص", ["خلاص"]))
        self.assertFalse(contains_any("الخلاصة", ["خلاص"]))

    def test_format_money(self):
        self.assertEqual(format_money(110.0), "110")
        self.assertEqual(format_money(110.5), "110.5")


if __name__ == "__main__":
    unittest.main()
