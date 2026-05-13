import shutil
from pathlib import Path
from typing import Dict, Iterable, List, Optional

from .config import BACKUPS_ROOT, INVENTORY_FILE, LOW_STOCK_LIMIT, PACKAGE_DATA_DIR
from .storage import atomic_write_json, read_json


class Inventory:
    def __init__(self, path: Path = INVENTORY_FILE) -> None:
        # Load the JSON inventory once and keep it in memory for fast lookup.
        self.path = path
        self.products: List[Dict[str, object]] = []
        self.load()

    def load(self) -> None:
        # Create the inventory file when it is missing, otherwise parse JSON safely.
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            bundled_inventory = PACKAGE_DATA_DIR / self.path.name
            if bundled_inventory.exists() and bundled_inventory != self.path:
                shutil.copy2(bundled_inventory, self.path)
                self.load()
                return
            self.products = []
            self.save()
            return
        try:
            products = read_json(self.path, [], BACKUPS_ROOT / "corrupt")
        except Exception as error:
            raise ValueError(
                f"Inventory file is missing, locked, or corrupt.\n"
                f"File: {self.path}\n"
                f"A copy was saved under: {BACKUPS_ROOT / 'corrupt'}"
            ) from error
        self.products = self._validated_products(products)

    def save(self) -> None:
        # Persist inventory atomically so stock is not corrupted by a partial write.
        atomic_write_json(self.path, self.products, BACKUPS_ROOT / "inventory", keep_backups=20)

    def find(self, query: str) -> List[Dict[str, object]]:
        # Search products by name or code using case-insensitive matching.
        term = query.strip().lower()
        if not term:
            return self.products[:]
        return [
            product
            for product in self.products
            if term in str(product.get("name", "")).lower()
            or term in str(product.get("code", "")).lower()
        ]

    def get_by_code(self, code: str) -> Optional[Dict[str, object]]:
        # Return the inventory product with the requested code.
        wanted = code.strip().lower()
        for product in self.products:
            if str(product.get("code", "")).lower() == wanted:
                return product
        return None

    def can_sell(self, code: str, quantity: int) -> bool:
        # Allow manual items, but enforce stock when the code exists in inventory.
        product = self.get_by_code(code)
        if product is None:
            return True
        return self._int_value(product, "stock") >= quantity

    def stock_after_sale(self, code: str, quantity: int) -> Optional[int]:
        # Return projected stock so the table can color low-stock rows.
        product = self.get_by_code(code)
        if product is None:
            return None
        return self._int_value(product, "stock") - quantity

    def category_for(self, code: str) -> str:
        # Return the product category used for row color hints.
        product = self.get_by_code(code)
        return str(product.get("category", "General")) if product else "General"

    def price_for(self, code: str) -> float:
        # Return inventory price for drag/drop or quick code entry.
        product = self.get_by_code(code)
        return self._float_value(product, "price") if product else 0.0

    def decrease_stock(self, cart_items: Iterable[object]) -> None:
        # Validate the whole sale before mutating stock, then save once.
        items = list(cart_items)
        for item in items:
            product = self.get_by_code(item.code)
            if product is None:
                continue
            if self._int_value(product, "stock") < item.quantity:
                raise ValueError(f"Insufficient stock while billing: {item.code}")

        changed = False
        for item in items:
            product = self.get_by_code(item.code)
            if product is None:
                continue
            product["stock"] = self._int_value(product, "stock") - item.quantity
            changed = True
        if changed:
            self.save()

    def low_stock_products(self, limit: int = LOW_STOCK_LIMIT) -> List[Dict[str, object]]:
        # Return products at or below the alert threshold.
        return [product for product in self.products if self._int_value(product, "stock") <= limit]

    def _validated_products(self, products: object) -> List[Dict[str, object]]:
        # Validate inventory shape and normalize values before the GUI uses them.
        if not isinstance(products, list):
            raise ValueError("Inventory must be a JSON list of products.")
        validated: List[Dict[str, object]] = []
        seen_codes: set[str] = set()
        for index, product in enumerate(products, start=1):
            if not isinstance(product, dict):
                raise ValueError(f"Inventory row {index} must be an object.")
            name = str(product.get("name", "")).strip()
            code = str(product.get("code", "")).strip()
            if not name or not code:
                raise ValueError(f"Inventory row {index} requires name and code.")
            code_key = code.lower()
            if code_key in seen_codes:
                raise ValueError(f"Duplicate inventory code: {code}")
            seen_codes.add(code_key)
            validated.append(
                {
                    "name": name,
                    "code": code,
                    "price": self._float_value(product, "price"),
                    "stock": self._int_value(product, "stock"),
                    "category": str(product.get("category", "General")).strip() or "General",
                }
            )
        return validated

    @staticmethod
    def _float_value(product: Dict[str, object], key: str) -> float:
        # Convert numeric inventory fields and reject invalid values.
        try:
            value = float(product.get(key, 0))
        except (TypeError, ValueError) as error:
            raise ValueError(f"Invalid {key} for product {product.get('code', '')}") from error
        if value < 0:
            raise ValueError(f"{key} cannot be negative for product {product.get('code', '')}")
        return value

    @staticmethod
    def _int_value(product: Dict[str, object], key: str) -> int:
        # Convert stock-like fields to non-negative integers.
        value = Inventory._float_value(product, key)
        if int(value) != value:
            raise ValueError(f"{key} must be a whole number for product {product.get('code', '')}")
        return int(value)
