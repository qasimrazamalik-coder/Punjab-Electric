import json
import logging
import shutil
from datetime import datetime
from pathlib import Path
from typing import Iterable

from reportlab.graphics import renderPDF
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

from .config import BACKUP_DIR, BACKUPS_ROOT, BILLS_DIR, FOOTER_NOTE, LOGO_PNG_FILE, SHOP_ADDRESS, SHOP_NAME, SHOP_PHONE, TAX_RATE
from .storage import atomic_write_json

LOGGER = logging.getLogger(__name__)
LEFT_MARGIN = 18 * mm
RIGHT_MARGIN = 18 * mm
STATE_FILE = ".bill_state.json"


def next_bill_number(bills_dir: Path = BILLS_DIR) -> str:
    # Generate a persistent sequential bill number for the current date.
    try:
        bills_dir.mkdir(parents=True, exist_ok=True)
        today = datetime.now().strftime("%Y%m%d")
        state_path = bills_dir / STATE_FILE
        state = _read_bill_state(state_path)
        last_sequence = int(state.get("sequence", 0)) if state.get("date") == today else 0
        sequence = max(last_sequence, _max_sequence_from_files(bills_dir, today)) + 1
        _write_bill_state(state_path, {"date": today, "sequence": sequence})
        return f"BILL-{today}-{sequence:04d}"
    except OSError as error:
        LOGGER.exception("Could not prepare bill directory: %s", bills_dir)
        raise RuntimeError(f"Could not prepare bill directory: {bills_dir}") from error
    except (TypeError, ValueError, json.JSONDecodeError) as error:
        LOGGER.exception("Could not read bill sequence state: %s", bills_dir)
        raise RuntimeError(f"Could not read bill sequence state: {bills_dir}") from error


def _read_bill_state(path: Path) -> dict:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _write_bill_state(path: Path, state: dict) -> None:
    atomic_write_json(path, state, BACKUPS_ROOT / "bill-state", keep_backups=20)


def _max_sequence_from_files(bills_dir: Path, today: str) -> int:
    max_sequence = 0
    for path in bills_dir.glob(f"BILL-{today}-*.pdf"):
        try:
            sequence = int(path.stem.rsplit("-", 1)[-1])
        except ValueError:
            continue
        max_sequence = max(max_sequence, sequence)
    return max_sequence


def generate_receipt(cart, bills_dir: Path = BILLS_DIR) -> Path:
    # Create a styled PDF receipt and a JSON bill backup.
    try:
        bills_dir.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        LOGGER.exception("Could not create bill directory: %s", bills_dir)
        raise RuntimeError(f"Could not create bill directory: {bills_dir}") from error
    bill_no = next_bill_number(bills_dir)
    pdf_path = bills_dir / f"{bill_no}.pdf"
    temp_pdf_path = bills_dir / f"{bill_no}.pdf.tmp"
    backup_path = bills_dir / f"{bill_no}.json"
    now = datetime.now()

    try:
        doc = canvas.Canvas(str(temp_pdf_path), pagesize=A4)
        width, height = A4
        y = height - 18 * mm
        _draw_header(doc, width, y, bill_no, now, LOGO_PNG_FILE)
        y -= 46 * mm
        y = _draw_items(doc, cart.items, width, y)
        _draw_totals(doc, cart, width, y, bill_no)
        doc.save()
        temp_pdf_path.replace(pdf_path)
        _write_backup(backup_path, cart, bill_no, now)
    except Exception as error:
        if temp_pdf_path.exists():
            temp_pdf_path.unlink(missing_ok=True)
        LOGGER.exception("Receipt generation failed")
        raise RuntimeError(f"Could not generate PDF receipt: {error}") from error
    LOGGER.info("Generated receipt: %s", pdf_path)
    return pdf_path


def backup_bill(pdf_path: Path, backup_dir: Path = BACKUP_DIR) -> Path:
    # Copy the PDF into the backup folder for extra safety.
    try:
        backup_dir.mkdir(parents=True, exist_ok=True)
        target = backup_dir / pdf_path.name
        shutil.copy2(pdf_path, target)
        LOGGER.info("Backed up receipt: %s", target)
        return target
    except OSError as error:
        LOGGER.exception("Could not back up receipt: %s", pdf_path)
        raise RuntimeError(f"Could not back up receipt: {pdf_path}") from error


def _draw_header(doc: canvas.Canvas, width: float, y: float, bill_no: str, now: datetime, logo_file: Path) -> None:
    # Draw a clean centered receipt header with logo, shop details, and bill metadata.
    _draw_logo(doc, logo_file, (width / 2) - 10 * mm, y - 14 * mm, 20 * mm, 14 * mm)
    doc.setFillColor(colors.HexColor("#111827"))
    doc.setFont("Helvetica-Bold", 18)
    doc.drawCentredString(width / 2, y - 20 * mm, SHOP_NAME)
    doc.setFont("Helvetica", 9)
    doc.drawCentredString(width / 2, y - 26 * mm, SHOP_ADDRESS)
    doc.drawCentredString(width / 2, y - 31 * mm, f"Phone: {SHOP_PHONE}")
    _draw_dashed_separator(doc, LEFT_MARGIN, width - RIGHT_MARGIN, y - 36 * mm)
    doc.setFont("Helvetica", 9)
    doc.drawString(LEFT_MARGIN, y - 42 * mm, f"Bill No: {bill_no}")
    doc.setFont("Helvetica", 9)
    doc.drawRightString(width - RIGHT_MARGIN, y - 42 * mm, now.strftime("%d-%m-%Y %I:%M %p"))


def _draw_logo(doc: canvas.Canvas, logo_file: Path, x: float, y: float, w: float, h: float) -> None:
    # Draw a raster logo if available, otherwise use a clean text fallback.
    doc.setFillColor(colors.HexColor("#14b8a6"))
    doc.roundRect(x, y, w, h, 3 * mm, fill=True, stroke=False)
    try:
        if logo_file.exists() and logo_file.suffix.lower() in {".png", ".jpg", ".jpeg"}:
            doc.drawImage(str(logo_file), x + 1 * mm, y + 1 * mm, w - 2 * mm, h - 2 * mm, preserveAspectRatio=True, mask="auto")
            return
    except Exception:
        LOGGER.exception("Could not draw logo file: %s", logo_file)
    doc.setFillColor(colors.white)
    doc.setFont("Helvetica-Bold", 10)
    doc.drawCentredString(x + (w / 2), y + 5 * mm, "PE")


def _draw_items(doc: canvas.Canvas, items: Iterable[object], width: float, y: float) -> float:
    # Render a neat item table with readable numeric alignment.
    headers = ["Item", "Code", "Qty", "Unit Price", "Total"]
    xs = [LEFT_MARGIN, 80 * mm, 112 * mm, 136 * mm, width - RIGHT_MARGIN]
    _draw_dashed_separator(doc, LEFT_MARGIN, width - RIGHT_MARGIN, y + 2 * mm)
    doc.setFillColor(colors.HexColor("#f1f5f9"))
    doc.rect(LEFT_MARGIN, y - 6 * mm, width - LEFT_MARGIN - RIGHT_MARGIN, 8 * mm, fill=True, stroke=False)
    doc.setFillColor(colors.HexColor("#111827"))
    doc.setFont("Helvetica-Bold", 9)
    doc.drawString(xs[0], y - 3 * mm, headers[0])
    doc.drawString(xs[1], y - 3 * mm, headers[1])
    doc.drawRightString(xs[2] + 8 * mm, y - 3 * mm, headers[2])
    doc.drawRightString(xs[3] + 18 * mm, y - 3 * mm, headers[3])
    doc.drawRightString(xs[4], y - 3 * mm, headers[4])

    doc.setFont("Helvetica", 9)
    y -= 12 * mm
    for item in items:
        if y < 35 * mm:
            doc.showPage()
            y = 270 * mm
            _draw_dashed_separator(doc, LEFT_MARGIN, width - RIGHT_MARGIN, y + 6 * mm)
        doc.setFillColor(colors.HexColor("#111827"))
        doc.drawString(xs[0], y, item.name[:32])
        doc.drawString(xs[1], y, item.code[:16])
        doc.drawRightString(xs[2] + 8 * mm, y, str(item.quantity))
        doc.drawRightString(xs[3] + 18 * mm, y, f"{item.unit_price:,.2f}")
        doc.drawRightString(xs[4], y, f"{item.total:,.2f}")
        doc.setStrokeColor(colors.HexColor("#e5e7eb"))
        doc.line(LEFT_MARGIN, y - 3 * mm, width - RIGHT_MARGIN, y - 3 * mm)
        y -= 7 * mm
    return y


def _draw_totals(doc: canvas.Canvas, cart, width: float, y: float, bill_no: str) -> None:
    # Draw subtotal, tax line, bold total, QR code, dashed separator, and footer note.
    y -= 6 * mm
    right = width - RIGHT_MARGIN
    label = width - 70 * mm
    _draw_dashed_separator(doc, LEFT_MARGIN, right, y + 5 * mm)
    doc.setFillColor(colors.HexColor("#111827"))
    doc.setFont("Helvetica", 10)
    doc.drawString(label, y, "Subtotal")
    doc.drawRightString(right, y, f"Rs. {cart.subtotal():,.2f}")
    y -= 7 * mm
    doc.drawString(label, y, "Tax (off)" if cart.tax() == 0 else f"Tax ({TAX_RATE * 100:.0f}%)")
    doc.drawRightString(right, y, f"Rs. {cart.tax():,.2f}")
    y -= 4 * mm
    doc.setStrokeColor(colors.HexColor("#cbd5e1"))
    doc.line(label, y, right, y)
    y -= 7 * mm
    doc.setFont("Helvetica-Bold", 14)
    doc.setFillColor(colors.HexColor("#0f766e"))
    doc.drawString(label, y, "Grand Total")
    doc.drawRightString(right, y, f"Rs. {cart.total():,.2f}")
    qr_y = max(32 * mm, y - 18 * mm)
    _draw_qr(doc, bill_no, cart.total(), LEFT_MARGIN, qr_y)
    _draw_dashed_separator(doc, LEFT_MARGIN, right, 27 * mm)
    doc.setFont("Helvetica", 9)
    doc.setFillColor(colors.HexColor("#475569"))
    doc.drawCentredString(width / 2, 18 * mm, FOOTER_NOTE)


def _draw_qr(doc: canvas.Canvas, bill_no: str, total: float, x: float, y: float) -> None:
    # Create a QR code with the bill number and amount.
    qr = QrCodeWidget(f"{bill_no}|TOTAL={total:.2f}|{SHOP_NAME}")
    bounds = qr.getBounds()
    size = 24 * mm
    scale_x = size / (bounds[2] - bounds[0])
    scale_y = size / (bounds[3] - bounds[1])
    drawing = Drawing(size, size, transform=[scale_x, 0, 0, scale_y, 0, 0])
    drawing.add(qr)
    renderPDF.draw(drawing, doc, x, y)
    doc.setFillColor(colors.HexColor("#111827"))
    doc.setFont("Helvetica", 8)
    doc.drawString(x, y - 4 * mm, "Scan for bill reference")


def _draw_dashed_separator(doc: canvas.Canvas, x1: float, x2: float, y: float) -> None:
    # Draw a dashed receipt-style separator and restore solid lines afterward.
    doc.setStrokeColor(colors.HexColor("#94a3b8"))
    doc.setDash(2, 2)
    doc.line(x1, y, x2, y)
    doc.setDash()


def _write_backup(path: Path, cart, bill_no: str, now: datetime) -> None:
    # Save bill data as JSON for searching, debugging, and recovery.
    data = {
        "bill_no": bill_no,
        "date": now.isoformat(timespec="seconds"),
        "items": [
            {
                "name": item.name,
                "code": item.code,
                "quantity": item.quantity,
                "unit_price": item.unit_price,
                "category": item.category,
                "total": item.total,
            }
            for item in cart.items
        ],
        "subtotal": cart.subtotal(),
        "tax_enabled": getattr(cart, "tax_enabled", False),
        "tax_rate": getattr(cart, "tax_rate", TAX_RATE),
        "tax": cart.tax(),
        "total": cart.total(),
    }
    try:
        atomic_write_json(path, data, BACKUPS_ROOT / "bills-json", keep_backups=50)
    except OSError as error:
        LOGGER.exception("Could not write JSON bill backup: %s", path)
        raise RuntimeError(f"Could not write JSON bill backup: {path}") from error
