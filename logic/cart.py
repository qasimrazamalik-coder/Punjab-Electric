from dataclasses import dataclass
from typing import Dict, List, Optional

from .config import TAX_ENABLED_DEFAULT, TAX_RATE


@dataclass(slots=True)
class CartItem:
    name: str
    code: str
    quantity: int
    unit_price: float
    category: str = "General"
    stock_after_sale: Optional[int] = None

    @property
    def total(self) -> float:
        # Compute the row total lazily so each cart item stays lightweight.
        return self.quantity * self.unit_price

    def to_dict(self) -> Dict[str, object]:
        return {
            "name": self.name,
            "code": self.code,
            "quantity": self.quantity,
            "unit_price": self.unit_price,
            "category": self.category,
            "stock_after_sale": self.stock_after_sale,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, object]) -> "CartItem":
        return cls(
            str(data.get("name", "")),
            str(data.get("code", "")),
            int(data.get("quantity", 1)),
            float(data.get("unit_price", 0)),
            str(data.get("category", "General")),
            data.get("stock_after_sale") if data.get("stock_after_sale") is None else int(data.get("stock_after_sale")),
        )


class Cart:
    def __init__(self, tax_enabled: bool = TAX_ENABLED_DEFAULT, tax_rate: float = TAX_RATE) -> None:
        # Store cart rows in a compact list; this is fast for a shop counter cart.
        self.items: List[CartItem] = []
        self.tax_enabled = tax_enabled
        self.tax_rate = tax_rate

    def add_item(
        self,
        name: str,
        code: str,
        quantity: int,
        unit_price: float,
        category: str = "General",
        stock_after_sale: Optional[int] = None,
    ) -> None:
        # Validate the entry before mutating cart state.
        name, code, quantity, unit_price = self._validated_item(name, code, quantity, unit_price)

        # Merge with an existing row when the item code already exists.
        for item in self.items:
            if item.code.lower() == code.lower():
                item.quantity += quantity
                item.name = name
                item.unit_price = unit_price
                item.category = category or "General"
                item.stock_after_sale = stock_after_sale
                return

        # Add a new row if the code is not already in the active cart.
        self.items.append(CartItem(name, code, quantity, unit_price, category or "General", stock_after_sale))

    def update_at(
        self,
        index: int,
        name: str,
        code: str,
        quantity: int,
        unit_price: float,
        category: str = "General",
        stock_after_sale: Optional[int] = None,
    ) -> None:
        # Replace one row, or merge into another row if the edited code already exists.
        if not 0 <= index < len(self.items):
            raise ValueError("Select a valid cart row first.")
        name, code, quantity, unit_price = self._validated_item(name, code, quantity, unit_price)
        for existing_index, item in enumerate(self.items):
            if existing_index != index and item.code.lower() == code.lower():
                item.quantity += quantity
                item.name = name
                item.unit_price = unit_price
                item.category = category or "General"
                item.stock_after_sale = stock_after_sale
                self.items.pop(index)
                return
        self.items[index] = CartItem(name, code, quantity, unit_price, category or "General", stock_after_sale)

    def remove_at(self, index: int) -> None:
        # Remove the selected row if the index is valid.
        if 0 <= index < len(self.items):
            self.items.pop(index)

    def clear(self) -> None:
        # Empty the current bill after receipt generation or tab reset.
        self.items.clear()

    def to_dict(self) -> Dict[str, object]:
        return {
            "items": [item.to_dict() for item in self.items],
            "tax_enabled": self.tax_enabled,
            "tax_rate": self.tax_rate,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, object]) -> "Cart":
        cart = cls()
        cart.tax_enabled = bool(data.get("tax_enabled", TAX_ENABLED_DEFAULT))
        cart.tax_rate = float(data.get("tax_rate", TAX_RATE))
        for item_data in data.get("items", []):
            if isinstance(item_data, dict):
                item = CartItem.from_dict(item_data)
                cart.add_item(item.name, item.code, item.quantity, item.unit_price, item.category, item.stock_after_sale)
        return cart

    def quantity_for_code(self, code: str, exclude_index: Optional[int] = None) -> int:
        # Return the quantity already in the cart for stock validation.
        wanted = code.strip().lower()
        return sum(
            item.quantity
            for index, item in enumerate(self.items)
            if item.code.lower() == wanted and index != exclude_index
        )

    def subtotal(self) -> float:
        # Use a generator to avoid temporary lists.
        return sum(item.total for item in self.items)

    def tax(self) -> float:
        # Calculate tax from the current subtotal.
        return self.subtotal() * self.tax_rate if self.tax_enabled else 0.0

    def total(self) -> float:
        # Return the final amount payable.
        return self.subtotal() + self.tax()

    @staticmethod
    def _validated_item(name: str, code: str, quantity: int, unit_price: float) -> tuple[str, str, int, float]:
        # Normalize and validate a cart row from GUI or tests.
        clean_name = name.strip()
        clean_code = code.strip()
        if not clean_name or not clean_code:
            raise ValueError("Name and code are required.")
        if quantity <= 0:
            raise ValueError("Quantity must be greater than zero.")
        if unit_price < 0:
            raise ValueError("Price cannot be negative.")
        return clean_name, clean_code, int(quantity), float(unit_price)
