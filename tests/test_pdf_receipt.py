import json
import tempfile
import unittest
from pathlib import Path

from logic.cart import Cart
from logic.pdf_receipt import generate_receipt, next_bill_number


class PdfReceiptTests(unittest.TestCase):
    def test_bill_number_persists_even_if_old_pdf_is_deleted(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            bills_dir = Path(temp_dir)

            self.assertEqual(next_bill_number(bills_dir), "BILL-" + self.today_from_state(bills_dir) + "-0001")
            for path in bills_dir.glob("*.pdf"):
                path.unlink()

            today = self.today_from_state(bills_dir)
            self.assertEqual(next_bill_number(bills_dir), f"BILL-{today}-0002")

    def test_generate_receipt_writes_pdf_and_json(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            bills_dir = Path(temp_dir)
            cart = Cart()
            cart.add_item("Milk", "MILK001", 2, 100)

            pdf_path = generate_receipt(cart, bills_dir)
            json_path = pdf_path.with_suffix(".json")

            self.assertTrue(pdf_path.exists())
            self.assertTrue(json_path.exists())
            data = json.loads(json_path.read_text(encoding="utf-8"))
            self.assertEqual(data["items"][0]["code"], "MILK001")
            self.assertEqual(data["total"], 200)
            self.assertEqual(data["tax"], 0)

    @staticmethod
    def today_from_state(bills_dir):
        state = json.loads((bills_dir / ".bill_state.json").read_text(encoding="utf-8"))
        return state["date"]


if __name__ == "__main__":
    unittest.main()
