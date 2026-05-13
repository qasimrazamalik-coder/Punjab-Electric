import unittest

from logic.cart import Cart


class CartTests(unittest.TestCase):
    def test_totals_do_not_include_hidden_tax_by_default(self):
        cart = Cart()
        cart.add_item("Milk", "MILK001", 2, 100)

        self.assertEqual(cart.subtotal(), 200)
        self.assertEqual(cart.tax(), 0)
        self.assertEqual(cart.total(), 200)

    def test_tax_is_only_applied_when_explicitly_enabled(self):
        cart = Cart(tax_enabled=True, tax_rate=0.05)
        cart.add_item("Milk", "MILK001", 2, 100)

        self.assertEqual(cart.subtotal(), 200)
        self.assertEqual(cart.tax(), 10)
        self.assertEqual(cart.total(), 210)

    def test_add_item_merges_same_code(self):
        cart = Cart()
        cart.add_item("Milk", "MILK001", 1, 100)
        cart.add_item("Milk Pack", "milk001", 2, 110)

        self.assertEqual(len(cart.items), 1)
        self.assertEqual(cart.items[0].quantity, 3)
        self.assertEqual(cart.items[0].unit_price, 110)

    def test_update_merges_duplicate_code(self):
        cart = Cart()
        cart.add_item("Milk", "MILK001", 1, 100)
        cart.add_item("Sugar", "SUG001", 2, 190)

        cart.update_at(1, "Milk Pack", "MILK001", 3, 120)

        self.assertEqual(len(cart.items), 1)
        self.assertEqual(cart.items[0].code, "MILK001")
        self.assertEqual(cart.items[0].quantity, 4)
        self.assertEqual(cart.items[0].unit_price, 120)


if __name__ == "__main__":
    unittest.main()
