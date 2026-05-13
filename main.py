import sys
from pathlib import Path

from gui.app import run_app
from logic.cart import Cart
from logic.config import APP_DATA_ROOT, SESSION_FILE, ensure_app_dirs
from logic.pdf_receipt import generate_receipt
from logic.storage import atomic_write_json, read_json
from logic.startup import is_startup_enabled, set_startup_enabled


def smoke_receipt(output_dir: str) -> int:
    ensure_app_dirs()
    cart = Cart()
    cart.add_item("Smoke Test Item", "SMOKE001", 1, 10.0)
    pdf_path = generate_receipt(cart, Path(output_dir))
    print(pdf_path)
    return 0


def smoke_session() -> int:
    ensure_app_dirs()
    cart_one = Cart()
    cart_two = Cart()
    cart_one.add_item("Smoke Milk", "SMK001", 2, 25.0)
    cart_two.add_item("Smoke Tea", "SMK002", 1, 40.0)
    payload = {
        "version": 1,
        "reason": "packaged smoke session",
        "current_index": 1,
        "theme": "dark",
        "carts": [cart_one.to_dict(), cart_two.to_dict()],
        "recovery": {"has_unsaved_work": True, "bill_count": 2},
    }
    atomic_write_json(SESSION_FILE, payload)
    restored = read_json(SESSION_FILE, {})
    carts = [Cart.from_dict(item) for item in restored.get("carts", [])]
    assert len(carts) == 2
    assert carts[0].items[0].code == "SMK001"
    print(APP_DATA_ROOT)
    return 0


def smoke_startup() -> int:
    original = is_startup_enabled()
    set_startup_enabled(True)
    assert is_startup_enabled()
    set_startup_enabled(original)
    assert is_startup_enabled() == original
    print("startup-ok")
    return 0


def smoke_reportlab() -> int:
    from reportlab.graphics.barcode import code128

    assert code128.Code128("PE-TEST")
    print("reportlab-code128-ok")
    return 0


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--smoke-receipt":
        raise SystemExit(smoke_receipt(sys.argv[2]))
    if len(sys.argv) == 2 and sys.argv[1] == "--smoke-session":
        raise SystemExit(smoke_session())
    if len(sys.argv) == 2 and sys.argv[1] == "--smoke-startup":
        raise SystemExit(smoke_startup())
    if len(sys.argv) == 2 and sys.argv[1] == "--smoke-reportlab":
        raise SystemExit(smoke_reportlab())
    run_app()
