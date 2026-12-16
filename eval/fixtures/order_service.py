from dataclasses import dataclass


@dataclass
class OrderItem:
    sku: str
    quantity: int
    unit_price: float


class OrderProcessor:
    def __init__(self, tax_rate: float = 0.08) -> None:
        self.tax_rate = tax_rate

    def calculate_discount(self, subtotal: float, vip: bool) -> float:
        if subtotal <= 0:
            raise ValueError("Subtotal must be positive")
        if vip and subtotal >= 100.0:
            return round(subtotal * 0.15, 2)
        if subtotal >= 200.0:
            return round(subtotal * 0.10, 2)
        return 0.0

    def compute_total(self, items: list[OrderItem], vip: bool = False) -> float:
        if not items:
            return 0.0
        subtotal = sum(i.quantity * i.unit_price for i in items)
        discount = self.calculate_discount(subtotal, vip)
        taxable = max(0.0, subtotal - discount)
        return round(taxable * (1.0 + self.tax_rate), 2)
