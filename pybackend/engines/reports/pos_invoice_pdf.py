"""
Vyapar Billing & Smart POS — PDF Invoice & Thermal Receipt Generator
Supports A4 Executive Invoice, 80mm Thermal Receipt, and 58mm Thermal Receipt,
plus deterministic SVG QR code generation via ReportLab.
"""
from pathlib import Path
from datetime import datetime
from typing import Dict, Any, List
import json

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable
from reportlab.lib.styles import ParagraphStyle
from reportlab.graphics.shapes import Drawing
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics import renderSVG


def generate_qr_svg(target_url: str, size_px: int = 220) -> str:
    """Generates a crisp vector SVG QR code for Restaurant Digital Menu ordering."""
    qr_widget = QrCodeWidget(target_url)
    bounds = qr_widget.getBounds()
    w = bounds[2] - bounds[0]
    h = bounds[3] - bounds[1]
    d = Drawing(size_px, size_px, transform=[size_px / w, 0, 0, size_px / h, 0, 0])
    d.add(qr_widget)
    return renderSVG.drawToString(d)


def generate_pos_invoice_pdf(
    output_path: Path,
    bill: Dict[str, Any],
    biz_settings: Dict[str, Any],
    format_size: str = "a4"
) -> Path:
    """
    Generates an invoice PDF in 'a4', '80mm', or '58mm' format from persisted bill records.
    """
    fmt = (format_size or "a4").lower().strip()
    items: List[Dict[str, Any]] = bill.get("items", [])
    if isinstance(bill.get("items_json"), str):
        try:
            items = json.loads(bill["items_json"])
        except Exception:
            items = []

    biz_name = biz_settings.get("business_display_name") or "Vyapar Verse Store"
    biz_gstin = biz_settings.get("gstin") or ""
    biz_addr = biz_settings.get("address") or ""
    biz_phone = biz_settings.get("phone") or ""

    bill_no = bill.get("bill_number", "INV-0001")
    order_id = bill.get("order_id", "")
    cust_name = bill.get("customer_name") or "Walk-in Customer"
    cust_phone = bill.get("customer_phone") or ""
    created_at = bill.get("created_at") or datetime.utcnow().strftime("%Y-%m-%d %H:%M")
    if isinstance(created_at, datetime):
        created_at = created_at.strftime("%d %b %Y, %I:%M %p")

    if fmt in ("58mm", "80mm"):
        width = 58 * mm if fmt == "58mm" else 80 * mm
        # Estimate dynamic height based on item count
        est_height = (135 + len(items) * 14) * mm
        margin = 3 * mm if fmt == "58mm" else 4 * mm
        doc = SimpleDocTemplate(
            str(output_path),
            pagesize=(width, max(160 * mm, est_height)),
            leftMargin=margin,
            rightMargin=margin,
            topMargin=4 * mm,
            bottomMargin=4 * mm
        )
        fs = 7.2 if fmt == "58mm" else 8.2
        center_bold = ParagraphStyle("TC", fontName="Helvetica-Bold", fontSize=fs + 1.5, alignment=1, leading=fs + 3)
        center_norm = ParagraphStyle("TN", fontName="Helvetica", fontSize=fs - 0.5, alignment=1, leading=fs + 1.5)
        left_norm = ParagraphStyle("TL", fontName="Helvetica", fontSize=fs, leading=fs + 2)
        left_bold = ParagraphStyle("TLB", fontName="Helvetica-Bold", fontSize=fs, leading=fs + 2)
        right_norm = ParagraphStyle("TR", fontName="Helvetica", fontSize=fs, alignment=2, leading=fs + 2)

        story = [
            Paragraph(biz_name, center_bold),
        ]
        if biz_addr:
            story.append(Paragraph(biz_addr, center_norm))
        if biz_phone:
            story.append(Paragraph(f"Ph: {biz_phone}", center_norm))
        if biz_gstin:
            story.append(Paragraph(f"GSTIN: {biz_gstin}", center_norm))
        story.append(Spacer(1, 2 * mm))
        story.append(HRFlowable(width="100%", thickness=0.6, color=colors.black, dash=(2, 2)))
        story.append(Spacer(1, 1.5 * mm))

        story.append(Paragraph(f"<b>Bill:</b> {bill_no} | <b>Order:</b> {order_id}", left_norm))
        story.append(Paragraph(f"<b>Date:</b> {created_at}", left_norm))
        story.append(Paragraph(f"<b>Customer:</b> {cust_name} {('(' + cust_phone + ')') if cust_phone else ''}", left_norm))
        if bill.get("table_number"):
            story.append(Paragraph(f"<b>Table:</b> {bill['table_number']}", left_norm))
        story.append(Spacer(1, 1.5 * mm))
        story.append(HRFlowable(width="100%", thickness=0.6, color=colors.black, dash=(2, 2)))

        col_w = [width - 2 * margin - 24 * mm, 9 * mm, 15 * mm] if fmt == "58mm" else [width - 2 * margin - 32 * mm, 12 * mm, 20 * mm]
        t_data = [[Paragraph("<b>Item</b>", left_bold), Paragraph("<b>Qty</b>", right_norm), Paragraph("<b>Amt</b>", right_norm)]]
        for it in items:
            qty = it.get("qty", 1)
            line_tot = float(it.get("line_total", 0))
            t_data.append([
                Paragraph(str(it.get("name", ""))[:26], left_norm),
                Paragraph(f"{qty:g}", right_norm),
                Paragraph(f"{line_tot:,.2f}", right_norm)
            ])
        t = Table(t_data, colWidths=col_w)
        t.setStyle(TableStyle([("PADDING", (0, 0), (-1, -1), 1.5), ("LINEBELOW", (0, 0), (-1, 0), 0.5, colors.black)]))
        story.append(t)
        story.append(HRFlowable(width="100%", thickness=0.6, color=colors.black, dash=(2, 2)))
        story.append(Spacer(1, 1 * mm))

        story.append(Paragraph(f"Subtotal: Rs.{float(bill.get('subtotal', 0)):,.2f}", right_norm))
        if float(bill.get("discount_total", 0)) > 0:
            story.append(Paragraph(f"Discount: -Rs.{float(bill.get('discount_total', 0)):,.2f}", right_norm))
        if float(bill.get("tax_total", 0)) > 0:
            story.append(Paragraph(f"Tax: Rs.{float(bill.get('tax_total', 0)):,.2f}", right_norm))
        story.append(Paragraph(f"<b>GRAND TOTAL: Rs.{float(bill.get('grand_total', 0)):,.2f}</b>", ParagraphStyle("GT", fontName="Helvetica-Bold", fontSize=fs + 1.5, alignment=2, leading=fs + 4)))
        story.append(Spacer(1, 1.5 * mm))
        story.append(Paragraph(f"<b>Payment:</b> {bill.get('payment_status', 'UNPAID')} ({bill.get('payment_method', 'NONE')})", left_norm))
        story.append(Paragraph(f"Paid: Rs.{float(bill.get('amount_paid', 0)):,.2f} | Due: Rs.{float(bill.get('balance_due', 0)):,.2f}", left_norm))
        story.append(Spacer(1, 3 * mm))
        story.append(Paragraph("Thank you for your business! Visit again.", center_norm))

        doc.build(story)
        return output_path

    # Standard A4 Executive Invoice
    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=A4,
        leftMargin=32,
        rightMargin=32,
        topMargin=32,
        bottomMargin=32
    )

    navy = colors.HexColor("#14233D")
    saffron = colors.HexColor("#E99A3A")
    slate = colors.HexColor("#64748B")
    border = colors.HexColor("#CBD5E1")
    bg_alt = colors.HexColor("#F8FAFC")

    title_st = ParagraphStyle("InvTitle", fontName="Helvetica-Bold", fontSize=18, textColor=navy, leading=22)
    sub_st = ParagraphStyle("InvSub", fontName="Helvetica", fontSize=9, textColor=slate, leading=13)
    body_st = ParagraphStyle("InvBody", fontName="Helvetica", fontSize=9, textColor=colors.HexColor("#0C1729"), leading=13)
    bold_st = ParagraphStyle("InvBold", fontName="Helvetica-Bold", fontSize=9, textColor=colors.HexColor("#0C1729"), leading=13)
    th_st = ParagraphStyle("InvTh", fontName="Helvetica-Bold", fontSize=9, textColor=colors.white, leading=12)
    right_st = ParagraphStyle("InvRight", fontName="Helvetica", fontSize=9, alignment=2, textColor=colors.HexColor("#0C1729"), leading=13)
    right_bold = ParagraphStyle("InvRightBold", fontName="Helvetica-Bold", fontSize=9, alignment=2, textColor=navy, leading=13)

    header_left = (
        f"<font size=16 color='#14233D'><b>{biz_name}</b></font><br/>"
        f"<font size=8.5 color='#64748B'>{biz_addr or 'Retail & Commercial Enterprise'}</font><br/>"
        f"<font size=8.5 color='#64748B'>{('Phone: ' + biz_phone + '  ') if biz_phone else ''}{('GSTIN: ' + biz_gstin) if biz_gstin else ''}</font>"
    )
    header_right = (
        f"<font size=14 color='#E99A3A'><b>TAX / RETAIL INVOICE</b></font><br/>"
        f"<font size=8.5 color='#0C1729'><b>Bill No:</b> {bill_no}</font><br/>"
        f"<font size=8.5 color='#0C1729'><b>Order ID:</b> {order_id}</font><br/>"
        f"<font size=8 color='#64748B'>Date: {created_at}</font>"
    )

    story = []
    t_head = Table([[Paragraph(header_left, body_st), Paragraph(header_right, ParagraphStyle("HR", alignment=2, leading=13))]], colWidths=[310, 220])
    t_head.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("PADDING", (0, 0), (-1, -1), 0)]))
    story.append(t_head)
    story.append(HRFlowable(width="100%", thickness=2, color=saffron, spaceBefore=8, spaceAfter=10))

    # Customer & Bill Meta Box
    cust_table = Table([
        [
            Paragraph(f"<b>Billed To:</b><br/>{cust_name}<br/>{('Phone: ' + cust_phone) if cust_phone else ''}", body_st),
            Paragraph(
                f"<b>Payment Status:</b> {bill.get('payment_status', 'UNPAID')}<br/>"
                f"<b>Method:</b> {bill.get('payment_method', 'NONE')}<br/>"
                f"<b>Status:</b> {bill.get('bill_status', 'CONFIRMED')}",
                body_st
            )
        ]
    ], colWidths=[280, 250])
    cust_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), bg_alt),
        ("GRID", (0, 0), (-1, -1), 0.5, border),
        ("PADDING", (0, 0), (-1, -1), 8),
        ("VALIGN", (0, 0), (-1, -1), "TOP")
    ]))
    story.append(cust_table)
    story.append(Spacer(1, 12))

    # Items Table
    item_rows = [[
        Paragraph("<b>#</b>", th_st),
        Paragraph("<b>Item Description</b>", th_st),
        Paragraph("<b>Qty</b>", th_st),
        Paragraph("<b>Rate (Rs.)</b>", th_st),
        Paragraph("<b>Disc.</b>", th_st),
        Paragraph("<b>Tax</b>", th_st),
        Paragraph("<b>Amount (Rs.)</b>", th_st)
    ]]
    for idx, it in enumerate(items, start=1):
        qty = float(it.get("qty", 1))
        unit = it.get("unit", "pcs")
        price = float(it.get("unit_price", 0))
        disc = float(it.get("discount", 0))
        tax_amt = float(it.get("tax_amount", 0))
        line_tot = float(it.get("line_total", 0))
        item_rows.append([
            Paragraph(str(idx), body_st),
            Paragraph(f"<b>{it.get('name', '')}</b>" + (f"<br/><font size=7.5 color='#64748B'>SKU: {it.get('sku')}</font>" if it.get("sku") else ""), body_st),
            Paragraph(f"{qty:g} {unit}", right_st),
            Paragraph(f"{price:,.2f}", right_st),
            Paragraph(f"{disc:,.2f}", right_st),
            Paragraph(f"{tax_amt:,.2f}", right_st),
            Paragraph(f"<b>{line_tot:,.2f}</b>", right_st)
        ])

    t_items = Table(item_rows, colWidths=[25, 195, 55, 65, 55, 55, 80])
    t_items.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), navy),
        ("GRID", (0, 0), (-1, -1), 0.5, border),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, bg_alt]),
        ("PADDING", (0, 0), (-1, -1), 6),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE")
    ]))
    story.append(t_items)
    story.append(Spacer(1, 12))

    # Totals Summary
    tot_rows = [
        [Paragraph("Subtotal:", right_st), Paragraph(f"Rs. {float(bill.get('subtotal', 0)):,.2f}", right_bold)],
        [Paragraph("Discount:", right_st), Paragraph(f"- Rs. {float(bill.get('discount_total', 0)):,.2f}", right_bold)],
        [Paragraph("Tax:", right_st), Paragraph(f"Rs. {float(bill.get('tax_total', 0)):,.2f}", right_bold)],
        [Paragraph("<b>Grand Total:</b>", ParagraphStyle("GTL", fontName="Helvetica-Bold", fontSize=11, alignment=2, textColor=navy)),
         Paragraph(f"<b>Rs. {float(bill.get('grand_total', 0)):,.2f}</b>", ParagraphStyle("GTV", fontName="Helvetica-Bold", fontSize=11, alignment=2, textColor=navy))],
        [Paragraph("Amount Paid (Offline):", right_st), Paragraph(f"Rs. {float(bill.get('amount_paid', 0)):,.2f}", right_st)],
        [Paragraph("<b>Balance Due:</b>", right_bold), Paragraph(f"<b>Rs. {float(bill.get('balance_due', 0)):,.2f}</b>", right_bold)],
    ]
    t_tot = Table([[Spacer(1, 1), Table(tot_rows, colWidths=[130, 110])]], colWidths=[290, 240])
    t_tot.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("PADDING", (0, 0), (-1, -1), 0)]))
    story.append(t_tot)
    story.append(Spacer(1, 18))

    story.append(HRFlowable(width="100%", thickness=0.6, color=border))
    story.append(Spacer(1, 6))
    story.append(Paragraph("Generated by Vyapar Verse (VSS AI) • Offline Counter Payment Record • Thank you for your business!", sub_st))

    doc.build(story)
    return output_path
