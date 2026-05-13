import json
import tempfile
import unittest
from pathlib import Path

from logic.cart import Cart
from logic.inventory import Inventory


class InventoryTests(unittest.TestCase):
    def make_inventory(self, products):
        temp_dir = tempfile.TemporaryDirectory()
        path = Path(temp_dir.name) / "inventory.json"
        path.write_text(json.dumps(products), encoding="utf-8")
        return temp_dir, Inventory(path)

    def test_decrease_stock_validates_before_mutating(self):
        temp_dir, inventory = self.make_inventory(
            [
                {"name": "Milk", "code": "MILK001", "price": 100, "stock": 5},
                {"name": "Sugar", "code": "SUG001", "price": 190, "stock": 1},
            ]
        )
        self.addCleanup(temp_dir.cleanup)
        cart = Cart()
        cart.add_item("Milk", "MILK001", 2, 100)
        cart.add_item("Sugar", "SUG001", 2, 190)

        with self.assertRaises(ValueError):
            inventory.decrease_stock(cart.items)

        self.assertEqual(inventory.get_by_code("MILK001")["stock"], 5)
        self.assertEqual(inventory.get_by_code("SUG001")["stock"], 1)

    def test_decrease_stock_saves_once_sale_is_valid(self):
        temp_dir, inventory = self.make_inventory(
            [{"name": "Milk", "code": "MILK001", "price": 100, "stock": 5}]
        )
        self.addCleanup(temp_dir.cleanup)
        cart = Cart()
        cart.add_item("Milk", "MILK001", 2, 100)

        inventory.decrease_stock(cart.items)
        reloaded = Inventory(inventory.path)

        self.assertEqual(reloaded.get_by_code("MILK001")["stock"], 3)

    def test_duplicate_inventory_codes_are_rejected(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        path = Path(temp_dir.name) / "inventory.json"
        path.write_text(
            json.dumps(
                [
                    {"name": "Milk", "code": "MILK001", "price": 100, "stock": 5},
                    {"name": "Milk 2", "code": "milk001", "price": 110, "stock": 6},
                ]
            ),
            encoding="utf-8",
        )

        with self.assertRaises(ValueError):
            Inventory(path)


if __name__ == "__main__":
    unittest.main()
