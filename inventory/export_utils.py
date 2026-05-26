"""
Export utilities — PDF (ReportLab) and Excel (openpyxl) for all modules.
Each function returns an HttpResponse with the appropriate content type.
"""
from django.http import HttpResponse
from django.utils import timezone
import io

# ── Shared helpers ────────────────────────────────────────────────────────────

def _doc_meta(cfg, title, prepared_by, approved_by=None):
    """Return a dict of common document metadata."""
    return {
        'company': cfg.company_name or 'Company',
        'address': cfg.company_address or '',
        'phone': cfg.company_phone or '',
        'email': cfg.company_email or '',
        'currency': cfg.currency_symbol or '$',
        'title': title,
        'prepared_by': prepared_by,
        'approved_by': approved_by or '—',
        'generated_at': timezone.now().strftime('%Y-%m-%d %H:%M'),
    }


# ══════════════════════════════════════════════════════════════════════════════
# PDF helpers (ReportLab)
# ══════════════════════════════════════════════════════════════════════════════

def _pdf_header(canvas, doc, meta):
    """Draw company header + document info on every page."""
    from reportlab.lib.units import cm
    from reportlab.lib import colors
    canvas.saveState()
    w, h = doc.pagesize

    # Blue header bar
    canvas.setFillColor(colors.HexColor('#1a2b4a'))
    canvas.rect(0, h - 2.8 * cm, w, 2.8 * cm, fill=1, stroke=0)

    # Company name
    canvas.setFillColor(colors.white)
    canvas.setFont('Helvetica-Bold', 14)
    canvas.drawString(1.5 * cm, h - 1.3 * cm, meta['company'])

    # Address / contact
    canvas.setFont('Helvetica', 8)
    canvas.drawString(1.5 * cm, h - 1.9 * cm, meta['address'])
    canvas.drawString(1.5 * cm, h - 2.4 * cm,
                      f"Tel: {meta['phone']}   Email: {meta['email']}")

    # Document title (right side)
    canvas.setFont('Helvetica-Bold', 13)
    canvas.drawRightString(w - 1.5 * cm, h - 1.3 * cm, meta['title'])

    # Generated date
    canvas.setFont('Helvetica', 8)
    canvas.drawRightString(w - 1.5 * cm, h - 1.9 * cm,
                           f"Generated: {meta['generated_at']}")

    # Prepared / Approved line
    canvas.setFillColor(colors.HexColor('#f0f4ff'))
    canvas.rect(0, h - 3.6 * cm, w, 0.8 * cm, fill=1, stroke=0)
    canvas.setFillColor(colors.HexColor('#1a2b4a'))
    canvas.setFont('Helvetica', 8)
    canvas.drawString(1.5 * cm, h - 3.3 * cm,
                      f"Prepared by: {meta['prepared_by']}")
    canvas.drawRightString(w - 1.5 * cm, h - 3.3 * cm,
                           f"Approved by: {meta['approved_by']}")

    # Page number footer
    canvas.setFillColor(colors.HexColor('#6b7280'))
    canvas.setFont('Helvetica', 7)
    canvas.drawCentredString(w / 2, 0.6 * cm,
                             f"Page {doc.page}")
    canvas.restoreState()


def _build_pdf(title, meta, table_data, col_widths, filename):
    """Build a PDF with a styled table and return an HttpResponse."""
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Spacer
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.units import cm
    from reportlab.lib import colors

    buf = io.BytesIO()
    page = landscape(A4) if len(col_widths) > 6 else A4
    doc = SimpleDocTemplate(
        buf, pagesize=page,
        leftMargin=1.5 * cm, rightMargin=1.5 * cm,
        topMargin=4.2 * cm, bottomMargin=1.5 * cm,
    )

    # Use a closure so ReportLab's (canvas, doc) signature works cleanly
    def header_cb(canvas, doc):
        _pdf_header(canvas, doc, meta)

    # Header row style
    n_cols = len(table_data[0])
    style = TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1a2b4a')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 9),
        ('ALIGN', (0, 0), (-1, 0), 'CENTER'),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 7),
        ('TOPPADDING', (0, 0), (-1, 0), 7),
        # Data rows
        ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 1), (-1, -1), 8),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1),
         [colors.white, colors.HexColor('#f8f9fa')]),
        ('GRID', (0, 0), (-1, -1), 0.4, colors.HexColor('#dee2e6')),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 1), (-1, -1), 5),
        ('BOTTOMPADDING', (0, 1), (-1, -1), 5),
    ])

    table = Table(table_data, colWidths=col_widths, repeatRows=1)
    table.setStyle(style)

    doc.build([table], onFirstPage=header_cb, onLaterPages=header_cb)
    buf.seek(0)

    resp = HttpResponse(buf, content_type='application/pdf')
    resp['Content-Disposition'] = f'attachment; filename="{filename}"'
    return resp


# ══════════════════════════════════════════════════════════════════════════════
# Excel helpers (openpyxl)
# ══════════════════════════════════════════════════════════════════════════════

def _build_excel(title, meta, headers, rows, filename, totals_row=None):
    """Build an Excel workbook and return an HttpResponse."""
    from openpyxl import Workbook
    from openpyxl.styles import (Font, PatternFill, Alignment,
                                  Border, Side, numbers)
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = title[:31]

    dark = '1A2B4A'
    light = 'F0F4FF'
    accent = '3A7BD5'

    thin = Side(style='thin', color='DEE2E6')
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    # ── Row 1: Company name ──
    ws.merge_cells(f'A1:{get_column_letter(len(headers))}1')
    c = ws['A1']
    c.value = meta['company']
    c.font = Font(bold=True, size=14, color='FFFFFF')
    c.fill = PatternFill('solid', fgColor=dark)
    c.alignment = Alignment(horizontal='left', vertical='center')
    ws.row_dimensions[1].height = 22

    # ── Row 2: Address / contact ──
    ws.merge_cells(f'A2:{get_column_letter(len(headers))}2')
    c = ws['A2']
    c.value = f"{meta['address']}   Tel: {meta['phone']}   Email: {meta['email']}"
    c.font = Font(size=8, color='FFFFFF')
    c.fill = PatternFill('solid', fgColor=dark)
    c.alignment = Alignment(horizontal='left', vertical='center')
    ws.row_dimensions[2].height = 14

    # ── Row 3: Document title ──
    ws.merge_cells(f'A3:{get_column_letter(len(headers))}3')
    c = ws['A3']
    c.value = title
    c.font = Font(bold=True, size=12, color='FFFFFF')
    c.fill = PatternFill('solid', fgColor=accent)
    c.alignment = Alignment(horizontal='center', vertical='center')
    ws.row_dimensions[3].height = 20

    # ── Row 4: Prepared / Approved / Generated ──
    ws.merge_cells(f'A4:{get_column_letter(len(headers))}4')
    c = ws['A4']
    c.value = (f"Prepared by: {meta['prepared_by']}   |   "
               f"Approved by: {meta['approved_by']}   |   "
               f"Generated: {meta['generated_at']}")
    c.font = Font(size=8, color=dark)
    c.fill = PatternFill('solid', fgColor=light)
    c.alignment = Alignment(horizontal='left', vertical='center')
    ws.row_dimensions[4].height = 14

    ws.append([])  # blank row 5

    # ── Row 6: Column headers ──
    ws.append(headers)
    hdr_row = ws.max_row
    for col_idx, _ in enumerate(headers, 1):
        cell = ws.cell(row=hdr_row, column=col_idx)
        cell.font = Font(bold=True, size=9, color='FFFFFF')
        cell.fill = PatternFill('solid', fgColor=dark)
        cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        cell.border = border
    ws.row_dimensions[hdr_row].height = 18

    # ── Data rows ──
    for i, row in enumerate(rows):
        ws.append(row)
        r = ws.max_row
        fill_color = 'FFFFFF' if i % 2 == 0 else 'F8F9FA'
        for col_idx in range(1, len(headers) + 1):
            cell = ws.cell(row=r, column=col_idx)
            cell.fill = PatternFill('solid', fgColor=fill_color)
            cell.font = Font(size=8)
            cell.border = border
            cell.alignment = Alignment(vertical='center')

    # ── Totals row ──
    if totals_row:
        ws.append(totals_row)
        r = ws.max_row
        for col_idx in range(1, len(headers) + 1):
            cell = ws.cell(row=r, column=col_idx)
            cell.font = Font(bold=True, size=9, color='FFFFFF')
            cell.fill = PatternFill('solid', fgColor=accent)
            cell.border = border
            cell.alignment = Alignment(horizontal='center', vertical='center')

    # ── Auto-fit column widths ──
    for col in ws.columns:
        max_len = 0
        col_letter = get_column_letter(col[0].column)
        for cell in col:
            try:
                if cell.value:
                    max_len = max(max_len, len(str(cell.value)))
            except Exception:
                pass
        ws.column_dimensions[col_letter].width = min(max(max_len + 2, 10), 40)

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    resp = HttpResponse(
        buf,
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    resp['Content-Disposition'] = f'attachment; filename="{filename}"'
    return resp


# ══════════════════════════════════════════════════════════════════════════════
# SALES export
# ══════════════════════════════════════════════════════════════════════════════

def export_sales_pdf(sales, cfg, prepared_by, approved_by=None):
    from reportlab.lib.units import cm
    meta = _doc_meta(cfg, 'Sales Report', prepared_by, approved_by)
    sym = cfg.currency_symbol

    headers = ['Sale #', 'Customer', 'Store', 'Date', 'Status', 'Created By', 'Approved By', f'Total ({sym})']
    rows = [headers]
    grand = 0
    for s in sales:
        total = float(s.total)
        grand += total
        rows.append([
            str(s),
            str(s.customer) if s.customer else 'Walk-in',
            str(s.store) if s.store else '—',
            str(s.sale_date),
            s.get_status_display(),
            str(s.created_by) if s.created_by else '—',
            str(s.approved_by) if s.approved_by else '—',
            f'{sym}{total:,.2f}',
        ])
    rows.append(['', '', '', '', '', '', 'GRAND TOTAL', f'{sym}{grand:,.2f}'])

    widths = [2.2*cm, 3.5*cm, 2.8*cm, 2.2*cm, 2.5*cm, 3*cm, 3*cm, 2.8*cm]
    return _build_pdf('Sales Report', meta, rows, widths,
                      f'sales_report_{timezone.now().strftime("%Y%m%d")}.pdf')


def export_sales_excel(sales, cfg, prepared_by, approved_by=None):
    meta = _doc_meta(cfg, 'Sales Report', prepared_by, approved_by)
    sym = cfg.currency_symbol
    headers = ['Sale #', 'Customer', 'Store', 'Date', 'Status', 'Created By', 'Approved By', f'Total ({sym})']
    rows = []
    grand = 0
    for s in sales:
        total = float(s.total)
        grand += total
        rows.append([
            str(s),
            str(s.customer) if s.customer else 'Walk-in',
            str(s.store) if s.store else '—',
            str(s.sale_date),
            s.get_status_display(),
            str(s.created_by) if s.created_by else '—',
            str(s.approved_by) if s.approved_by else '—',
            total,
        ])
    totals = ['', '', '', '', '', '', 'GRAND TOTAL', grand]
    return _build_excel('Sales Report', meta, headers, rows,
                        f'sales_report_{timezone.now().strftime("%Y%m%d")}.xlsx', totals)


# ══════════════════════════════════════════════════════════════════════════════
# CUSTOMERS export
# ══════════════════════════════════════════════════════════════════════════════

def export_customers_pdf(customers, cfg, prepared_by, approved_by=None):
    from reportlab.lib.units import cm
    meta = _doc_meta(cfg, 'Customer List', prepared_by, approved_by)
    sym = cfg.currency_symbol
    headers = ['Name', 'Email', 'Phone', 'Address', f'Credit Limit ({sym})', 'Loyalty Pts']
    rows = [headers]
    for c in customers:
        rows.append([
            c.name,
            c.email or '—',
            c.phone or '—',
            (c.address[:40] + '…') if len(c.address) > 40 else (c.address or '—'),
            f'{sym}{float(c.credit_limit):,.2f}',
            str(c.loyalty_points),
        ])
    widths = [4*cm, 4.5*cm, 3*cm, 5*cm, 3.5*cm, 2.5*cm]
    return _build_pdf('Customer List', meta, rows, widths,
                      f'customers_{timezone.now().strftime("%Y%m%d")}.pdf')


def export_customers_excel(customers, cfg, prepared_by, approved_by=None):
    meta = _doc_meta(cfg, 'Customer List', prepared_by, approved_by)
    sym = cfg.currency_symbol
    headers = ['Name', 'Email', 'Phone', 'Address', f'Credit Limit ({sym})', 'Loyalty Points']
    rows = []
    for c in customers:
        rows.append([
            c.name, c.email or '—', c.phone or '—',
            c.address or '—',
            float(c.credit_limit),
            c.loyalty_points,
        ])
    return _build_excel('Customer List', meta, headers, rows,
                        f'customers_{timezone.now().strftime("%Y%m%d")}.xlsx')


# ══════════════════════════════════════════════════════════════════════════════
# RETURNS export
# ══════════════════════════════════════════════════════════════════════════════

def export_returns_pdf(returns, cfg, prepared_by, approved_by=None):
    from reportlab.lib.units import cm
    meta = _doc_meta(cfg, 'Returns Report', prepared_by, approved_by)
    headers = ['Return #', 'Type', 'Customer / Supplier', 'Related Sale', 'Date', 'Notes', 'Created By']
    rows = [headers]
    for r in returns:
        party = str(r.customer) if r.customer else (str(r.supplier) if r.supplier else '—')
        rows.append([
            str(r),
            r.get_return_type_display(),
            party,
            str(r.sale) if r.sale else '—',
            str(r.return_date),
            (r.notes[:40] + '…') if len(r.notes) > 40 else (r.notes or '—'),
            str(r.created_by) if r.created_by else '—',
        ])
    widths = [2.5*cm, 3*cm, 3.5*cm, 2.5*cm, 2.5*cm, 5*cm, 3*cm]
    return _build_pdf('Returns Report', meta, rows, widths,
                      f'returns_{timezone.now().strftime("%Y%m%d")}.pdf')


def export_returns_excel(returns, cfg, prepared_by, approved_by=None):
    meta = _doc_meta(cfg, 'Returns Report', prepared_by, approved_by)
    headers = ['Return #', 'Type', 'Customer / Supplier', 'Related Sale', 'Date', 'Notes', 'Created By']
    rows = []
    for r in returns:
        party = str(r.customer) if r.customer else (str(r.supplier) if r.supplier else '—')
        rows.append([
            str(r), r.get_return_type_display(), party,
            str(r.sale) if r.sale else '—',
            str(r.return_date),
            r.notes or '—',
            str(r.created_by) if r.created_by else '—',
        ])
    return _build_excel('Returns Report', meta, headers, rows,
                        f'returns_{timezone.now().strftime("%Y%m%d")}.xlsx')


# ══════════════════════════════════════════════════════════════════════════════
# PRODUCTS / INVENTORY export
# ══════════════════════════════════════════════════════════════════════════════

def export_products_pdf(products, cfg, prepared_by, approved_by=None):
    from reportlab.lib.units import cm
    meta = _doc_meta(cfg, 'Product / Inventory Report', prepared_by, approved_by)
    sym = cfg.currency_symbol
    headers = ['Name', 'SKU', 'Category', 'Supplier', f'Price ({sym})', f'Cost ({sym})', 'Stock', 'Low Stock At', 'Status']
    rows = [headers]
    for p in products:
        status = 'LOW STOCK' if p.is_low_stock else 'OK'
        rows.append([
            p.name,
            p.sku,
            str(p.category) if p.category else '—',
            str(p.supplier) if p.supplier else '—',
            f'{sym}{float(p.price):,.2f}',
            f'{sym}{float(p.cost_price):,.2f}',
            str(p.stock_quantity),
            str(p.low_stock_threshold),
            status,
        ])
    widths = [4*cm, 2.5*cm, 2.8*cm, 3*cm, 2.5*cm, 2.5*cm, 1.8*cm, 2.2*cm, 2.2*cm]
    return _build_pdf('Product / Inventory Report', meta, rows, widths,
                      f'products_{timezone.now().strftime("%Y%m%d")}.pdf')


def export_products_excel(products, cfg, prepared_by, approved_by=None):
    meta = _doc_meta(cfg, 'Product / Inventory Report', prepared_by, approved_by)
    sym = cfg.currency_symbol
    headers = ['Name', 'SKU', 'Category', 'Supplier',
               f'Price ({sym})', f'Cost ({sym})', 'Stock Qty', 'Low Stock At', 'Status']
    rows = []
    for p in products:
        rows.append([
            p.name, p.sku,
            str(p.category) if p.category else '—',
            str(p.supplier) if p.supplier else '—',
            float(p.price), float(p.cost_price),
            p.stock_quantity, p.low_stock_threshold,
            'LOW STOCK' if p.is_low_stock else 'OK',
        ])
    return _build_excel('Product Inventory', meta, headers, rows,
                        f'products_{timezone.now().strftime("%Y%m%d")}.xlsx')


# ══════════════════════════════════════════════════════════════════════════════
# SALES REPORT export (report_sales view — with totals)
# ══════════════════════════════════════════════════════════════════════════════

def export_report_sales_pdf(sales, cfg, prepared_by, approved_by=None, my_sales_only=False):
    title = 'My Sales Report' if my_sales_only else 'Sales Report'
    return export_sales_pdf(sales, cfg, prepared_by, approved_by)


def export_report_sales_excel(sales, cfg, prepared_by, approved_by=None, my_sales_only=False):
    title = 'My Sales Report' if my_sales_only else 'Sales Report'
    return export_sales_excel(sales, cfg, prepared_by, approved_by)


# ══════════════════════════════════════════════════════════════════════════════
# INVENTORY VALUATION export
# ══════════════════════════════════════════════════════════════════════════════

def export_inventory_pdf(products, cfg, prepared_by, approved_by=None):
    from reportlab.lib.units import cm
    meta = _doc_meta(cfg, 'Inventory Valuation Report', prepared_by, approved_by)
    sym = cfg.currency_symbol
    headers = ['Product', 'SKU', 'Category', 'Supplier',
               f'Cost ({sym})', f'Sell ({sym})', 'Stock', f'Value ({sym})', 'Status']
    rows = [headers]
    total_val = 0
    for p in products:
        val = float(p.stock_value)
        total_val += val
        rows.append([
            p.name[:30],
            p.sku,
            str(p.category) if p.category else '—',
            str(p.supplier) if p.supplier else '—',
            f'{sym}{float(p.cost_price):,.2f}',
            f'{sym}{float(p.price):,.2f}',
            str(p.stock_quantity),
            f'{sym}{val:,.2f}',
            'LOW' if p.is_low_stock else 'OK',
        ])
    rows.append(['', '', '', '', '', '', 'TOTAL VALUE', f'{sym}{total_val:,.2f}', ''])
    widths = [3.8*cm, 2.2*cm, 2.5*cm, 2.8*cm, 2.2*cm, 2.2*cm, 1.6*cm, 2.5*cm, 1.6*cm]
    return _build_pdf('Inventory Valuation Report', meta, rows, widths,
                      f'inventory_report_{timezone.now().strftime("%Y%m%d")}.pdf')


def export_inventory_excel(products, cfg, prepared_by, approved_by=None):
    meta = _doc_meta(cfg, 'Inventory Valuation Report', prepared_by, approved_by)
    sym = cfg.currency_symbol
    headers = ['Product', 'SKU', 'Category', 'Supplier',
               f'Cost Price ({sym})', f'Sell Price ({sym})', 'Stock Qty',
               f'Stock Value ({sym})', 'Status']
    rows = []
    total_val = 0
    for p in products:
        val = float(p.stock_value)
        total_val += val
        rows.append([
            p.name, p.sku,
            str(p.category) if p.category else '—',
            str(p.supplier) if p.supplier else '—',
            float(p.cost_price), float(p.price),
            p.stock_quantity, val,
            'LOW STOCK' if p.is_low_stock else 'OK',
        ])
    totals = ['', '', '', '', '', '', 'TOTAL VALUE', total_val, '']
    return _build_excel('Inventory Valuation', meta, headers, rows,
                        f'inventory_report_{timezone.now().strftime("%Y%m%d")}.xlsx', totals)


# ══════════════════════════════════════════════════════════════════════════════
# PURCHASES export
# ══════════════════════════════════════════════════════════════════════════════

def export_purchases_pdf(orders, cfg, prepared_by, approved_by=None):
    from reportlab.lib.units import cm
    meta = _doc_meta(cfg, 'Purchase Orders Report', prepared_by, approved_by)
    sym = cfg.currency_symbol
    headers = ['PO #', 'Supplier', 'Store', 'Order Date', 'Expected Date', 'Status', f'Total ({sym})']
    rows = [headers]
    grand = 0
    for o in orders:
        total = float(o.total)
        grand += total
        rows.append([
            str(o),
            str(o.supplier) if o.supplier else '—',
            str(o.store) if o.store else '—',
            str(o.order_date),
            str(o.expected_date) if o.expected_date else '—',
            o.get_status_display(),
            f'{sym}{total:,.2f}',
        ])
    rows.append(['', '', '', '', '', 'GRAND TOTAL', f'{sym}{grand:,.2f}'])
    widths = [2.5*cm, 4*cm, 3*cm, 2.5*cm, 2.5*cm, 2.5*cm, 2.8*cm]
    return _build_pdf('Purchase Orders Report', meta, rows, widths,
                      f'purchases_{timezone.now().strftime("%Y%m%d")}.pdf')


def export_purchases_excel(orders, cfg, prepared_by, approved_by=None):
    meta = _doc_meta(cfg, 'Purchase Orders Report', prepared_by, approved_by)
    sym = cfg.currency_symbol
    headers = ['PO #', 'Supplier', 'Store', 'Order Date', 'Expected Date', 'Status', f'Total ({sym})']
    rows = []
    grand = 0
    for o in orders:
        total = float(o.total)
        grand += total
        rows.append([
            str(o),
            str(o.supplier) if o.supplier else '—',
            str(o.store) if o.store else '—',
            str(o.order_date),
            str(o.expected_date) if o.expected_date else '—',
            o.get_status_display(),
            total,
        ])
    totals = ['', '', '', '', '', 'GRAND TOTAL', grand]
    return _build_excel('Purchase Orders', meta, headers, rows,
                        f'purchases_{timezone.now().strftime("%Y%m%d")}.xlsx', totals)


# ══════════════════════════════════════════════════════════════════════════════
# STOCK MOVEMENT export
# ══════════════════════════════════════════════════════════════════════════════

def export_stock_movement_pdf(transactions, days, cfg, prepared_by, approved_by=None):
    from reportlab.lib.units import cm
    title = f'Stock Movement — Last {days} Days'
    meta = _doc_meta(cfg, title, prepared_by, approved_by)
    headers = ['Product', 'SKU', 'Type', 'Qty Change', 'Notes', 'By', 'Date']
    rows = [headers]
    for t in transactions:
        rows.append([
            t.product.name[:28],
            t.product.sku,
            t.get_transaction_type_display(),
            f'{t.quantity:+d}',
            (t.notes[:35] + '…') if len(t.notes) > 35 else (t.notes or '—'),
            str(t.created_by) if t.created_by else '—',
            t.created_at.strftime('%Y-%m-%d %H:%M'),
        ])
    widths = [4*cm, 2.2*cm, 2.5*cm, 2.2*cm, 4.5*cm, 2.8*cm, 3.5*cm]
    return _build_pdf(title, meta, rows, widths,
                      f'stock_movement_{timezone.now().strftime("%Y%m%d")}.pdf')


def export_stock_movement_excel(transactions, days, cfg, prepared_by, approved_by=None):
    title = f'Stock Movement — Last {days} Days'
    meta = _doc_meta(cfg, title, prepared_by, approved_by)
    headers = ['Product', 'SKU', 'Type', 'Qty Change', 'Notes', 'Created By', 'Date']
    rows = []
    for t in transactions:
        rows.append([
            t.product.name, t.product.sku,
            t.get_transaction_type_display(),
            t.quantity,
            t.notes or '—',
            str(t.created_by) if t.created_by else '—',
            t.created_at.strftime('%Y-%m-%d %H:%M'),
        ])
    return _build_excel(title, meta, headers, rows,
                        f'stock_movement_{timezone.now().strftime("%Y%m%d")}.xlsx')
