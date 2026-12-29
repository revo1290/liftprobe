import sys
import unittest

sys.path.insert(0, "src")
from price import parse_price


class ParsePrice(unittest.TestCase):
    def test_plain_digits(self):
        self.assertEqual(parse_price("1200"), 1200)


if __name__ == "__main__":
    unittest.main()
