"""PDF rendering for monthly owner reports.

The monthly report payload is persisted as JSON in PostgreSQL (so the dashboard
and mobile app can render it), while the downloadable/archived artifact is a
formatted PDF generated from the same payload.
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from io import BytesIO
from typing import Any
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

_BRAND = colors.HexColor("#1F5D42")
_BRAND_DARK = colors.HexColor("#143D2C")
_BRAND_LIGHT = colors.HexColor("#EAF3EE")
_BORDER = colors.HexColor("#CDDCD3")
_MUTED = colors.HexColor("#5D6F65")
_INK = colors.HexColor("#1B2621")
_ROW_ALT = colors.HexColor("#F6FAF7")
_HEADER_SUBTLE = colors.HexColor("#DCEBE2")

_PAGE_MARGIN_X = 16 * mm
_PAGE_MARGIN_TOP = 15 * mm
_PAGE_MARGIN_BOTTOM = 18 * mm
_CONTENT_WIDTH = A4[0] - (2 * _PAGE_MARGIN_X)

_MONTH_LABELS = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)


# --------------------------------------------------------------------------- #
# Formatting helpers
# --------------------------------------------------------------------------- #
def _clean(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _humanize(value: Any) -> str:
    text = _clean(value).replace("_", " ")
    if not text:
        return "-"
    return f"{text[0].upper()}{text[1:]}"


def _as_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _as_list(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, dict)]


def _as_decimal(value: Any) -> Decimal | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, Decimal):
        return value if value.is_finite() else None
    if isinstance(value, (int, float)):
        try:
            parsed_float = Decimal(str(value))
        except InvalidOperation:
            return None
        return parsed_float if parsed_float.is_finite() else None
    text = str(value).strip().replace(",", "")
    if not text:
        return None
    try:
        parsed = Decimal(text)
    except (InvalidOperation, ValueError):
        return None
    return parsed if parsed.is_finite() else None


def _fmt_money(value: Any, currency: str) -> str:
    amount = _as_decimal(value)
    if amount is None:
        return "-"
    return f"{currency} {amount.quantize(Decimal('0.01')):,.2f}"


def _fmt_qty(value: Any) -> str:
    quantity = _as_decimal(value)
    if quantity is None:
        return "-"
    normalized = quantity.normalize()
    if normalized == 0:
        return "0"
    return format(normalized, "f")


def _fmt_int(value: Any) -> str:
    number = _as_decimal(value)
    if number is None:
        return "-" if value is None else _clean(value)
    return str(int(number))


def _fmt_datetime(value: Any) -> str:
    text = _clean(value)
    if not text:
        return ""
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return text
    if parsed.tzinfo is not None:
        return parsed.astimezone(UTC).strftime("%d %b %Y, %H:%M UTC")
    return parsed.strftime("%d %b %Y, %H:%M")


def _period_label(period: dict[str, Any]) -> str:
    label = _clean(period.get("label"))
    if label:
        return label
    year = _as_decimal(period.get("year"))
    month = _as_decimal(period.get("month"))
    if year is not None and month is not None and 1 <= int(month) <= 12:
        return f"{_MONTH_LABELS[int(month) - 1]} {int(year)}"
    return ""


# --------------------------------------------------------------------------- #
# PDF canvas with page numbers
# --------------------------------------------------------------------------- #
class _NumberedCanvas(canvas.Canvas):
    def __init__(
        self, *args: Any, footer_left: str = "", footer_right: str = "", **kwargs: Any
    ) -> None:
        canvas.Canvas.__init__(self, *args, **kwargs)
        self._footer_left = footer_left
        self._footer_right = footer_right
        self._saved_page_states: list[dict[str, Any]] = []

    def showPage(self) -> None:  # noqa: N802 - reportlab API
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self) -> None:
        page_count = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self._draw_footer(page_count)
            canvas.Canvas.showPage(self)
        canvas.Canvas.save(self)

    def _draw_footer(self, page_count: int) -> None:
        self.saveState()
        self.setStrokeColor(_BORDER)
        self.setLineWidth(0.5)
        line_y = 13 * mm
        self.line(_PAGE_MARGIN_X, line_y, A4[0] - _PAGE_MARGIN_X, line_y)
        self.setFont("Helvetica", 7.5)
        self.setFillColor(_MUTED)
        text_y = line_y - 4 * mm
        self.drawString(_PAGE_MARGIN_X, text_y, self._footer_left)
        right_label = f"Page {self._pageNumber} of {page_count}"
        if self._footer_right:
            right_label = f"{self._footer_right}  |  {right_label}"
        self.drawRightString(A4[0] - _PAGE_MARGIN_X, text_y, right_label)
        self.restoreState()


# --------------------------------------------------------------------------- #
# Styles and layout primitives
# --------------------------------------------------------------------------- #
def _styles() -> dict[str, ParagraphStyle]:
    return {
        "title": ParagraphStyle(
            "ReportTitle",
            fontName="Helvetica-Bold",
            fontSize=18,
            leading=22,
            textColor=colors.white,
        ),
        "subtitle": ParagraphStyle(
            "ReportSubtitle",
            fontName="Helvetica",
            fontSize=8.8,
            leading=12.5,
            textColor=_HEADER_SUBTLE,
        ),
        "section": ParagraphStyle(
            "SectionHeading",
            fontName="Helvetica-Bold",
            fontSize=10.5,
            leading=14,
            textColor=colors.white,
        ),
        "note": ParagraphStyle(
            "Note",
            fontName="Helvetica",
            fontSize=7.8,
            leading=10.5,
            textColor=_MUTED,
        ),
        "kpiLabel": ParagraphStyle(
            "KpiLabel",
            fontName="Helvetica-Bold",
            fontSize=7,
            leading=9,
            textColor=_MUTED,
        ),
        "kpiValue": ParagraphStyle(
            "KpiValue",
            fontName="Helvetica-Bold",
            fontSize=12,
            leading=15,
            textColor=_BRAND_DARK,
        ),
        "cellLeft": ParagraphStyle(
            "CellLeft",
            fontName="Helvetica",
            fontSize=8.2,
            leading=10.6,
            textColor=_INK,
            alignment=TA_LEFT,
        ),
        "cellRight": ParagraphStyle(
            "CellRight",
            fontName="Helvetica",
            fontSize=8.2,
            leading=10.6,
            textColor=_INK,
            alignment=TA_RIGHT,
        ),
        "headLeft": ParagraphStyle(
            "HeadLeft",
            fontName="Helvetica-Bold",
            fontSize=7.6,
            leading=9.6,
            textColor=_BRAND_DARK,
            alignment=TA_LEFT,
        ),
        "headRight": ParagraphStyle(
            "HeadRight",
            fontName="Helvetica-Bold",
            fontSize=7.6,
            leading=9.6,
            textColor=_BRAND_DARK,
            alignment=TA_RIGHT,
        ),
        "kvLabel": ParagraphStyle(
            "KvLabel",
            fontName="Helvetica",
            fontSize=8.7,
            leading=11.5,
            textColor=_MUTED,
        ),
        "kvLabelStrong": ParagraphStyle(
            "KvLabelStrong",
            fontName="Helvetica-Bold",
            fontSize=8.7,
            leading=11.5,
            textColor=_INK,
        ),
        "kvValue": ParagraphStyle(
            "KvValue",
            fontName="Helvetica-Bold",
            fontSize=8.7,
            leading=11.5,
            textColor=_INK,
            alignment=TA_RIGHT,
        ),
        "kvValueStrong": ParagraphStyle(
            "KvValueStrong",
            fontName="Helvetica-Bold",
            fontSize=9.4,
            leading=11.8,
            textColor=_BRAND_DARK,
            alignment=TA_RIGHT,
        ),
    }


def _p(text: Any, style: ParagraphStyle) -> Paragraph:
    return Paragraph(escape(_clean(text)).replace("\n", "<br/>"), style)


def _compact(rows: list[tuple[str, str, bool] | None]) -> list[tuple[str, str, bool]]:
    return [row for row in rows if row is not None]


def _kv_money(
    source: dict[str, Any],
    key: str,
    label: str,
    currency: str,
    *,
    emphasis: bool = False,
) -> tuple[str, str, bool] | None:
    if key not in source:
        return None
    return (label, _fmt_money(source.get(key), currency), emphasis)


def _kv_qty(source: dict[str, Any], key: str, label: str) -> tuple[str, str, bool] | None:
    if key not in source:
        return None
    return (label, _fmt_qty(source.get(key)), False)


def _kv_int(source: dict[str, Any], key: str, label: str) -> tuple[str, str, bool] | None:
    if key not in source:
        return None
    return (label, _fmt_int(source.get(key)), False)


def _header_table(
    title: str, subtitle_lines: list[str], styles: dict[str, ParagraphStyle]
) -> Table:
    cell: list[Any] = [_p(title, styles["title"])]
    if subtitle_lines:
        cell.append(Spacer(1, 2 * mm))
        cell.append(_p("  |  ".join(subtitle_lines), styles["subtitle"]))
    table = Table([[cell]], colWidths=[_CONTENT_WIDTH])
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), _BRAND_DARK),
                ("LEFTPADDING", (0, 0), (-1, -1), 7 * mm),
                ("RIGHTPADDING", (0, 0), (-1, -1), 7 * mm),
                ("TOPPADDING", (0, 0), (-1, -1), 6 * mm),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6 * mm),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    return table


def _kpi_table(data: dict[str, Any], currency: str, styles: dict[str, ParagraphStyle]) -> Table:
    sales = _as_dict(data.get("sales"))
    profitability = _as_dict(data.get("profitability"))
    purchases = _as_dict(data.get("purchases"))
    expenses = _as_dict(data.get("expenses"))
    cards = [
        ("Net sales", _fmt_money(sales.get("net_sales"), currency)),
        (
            "Est. gross margin",
            _fmt_money(profitability.get("estimated_gross_margin"), currency),
        ),
        ("Purchases", _fmt_money(purchases.get("total_cost"), currency)),
        ("Expenses", _fmt_money(expenses.get("total_amount"), currency)),
    ]
    label_row = [_p(label.upper(), styles["kpiLabel"]) for label, _ in cards]
    value_row = [_p(value, styles["kpiValue"]) for _, value in cards]
    width = _CONTENT_WIDTH / len(cards)
    table = Table([label_row, value_row], colWidths=[width] * len(cards))
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), _BRAND_LIGHT),
                ("BOX", (0, 0), (-1, -1), 0.5, _BORDER),
                ("LINEBEFORE", (1, 0), (-1, -1), 3, colors.white),
                ("LEFTPADDING", (0, 0), (-1, -1), 7),
                ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                ("TOPPADDING", (0, 0), (-1, 0), 6),
                ("BOTTOMPADDING", (0, 0), (-1, 0), 0),
                ("TOPPADDING", (0, 1), (-1, 1), 1),
                ("BOTTOMPADDING", (0, 1), (-1, 1), 7),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    return table


def _section_heading(title: str, styles: dict[str, ParagraphStyle]) -> Table:
    table = Table([[_p(title, styles["section"])]], colWidths=[_CONTENT_WIDTH])
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), _BRAND),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 4.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4.5),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ]
        )
    )
    return table


def _kv_table(
    rows: list[tuple[str, str, bool]], styles: dict[str, ParagraphStyle]
) -> Table:
    data = []
    commands: list[tuple[Any, ...]] = [
        ("BOX", (0, 0), (-1, -1), 0.4, _BORDER),
        ("INNERGRID", (0, 0), (-1, -1), 0.35, _BORDER),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]
    for index, (label, value, emphasis) in enumerate(rows):
        label_style = styles["kvLabelStrong"] if emphasis else styles["kvLabel"]
        value_style = styles["kvValueStrong"] if emphasis else styles["kvValue"]
        data.append([_p(label, label_style), _p(value, value_style)])
        if emphasis:
            commands.append(("BACKGROUND", (0, index), (-1, index), _BRAND_LIGHT))
        elif index % 2 == 1:
            commands.append(("BACKGROUND", (0, index), (-1, index), _ROW_ALT))
    table = Table(data, colWidths=[_CONTENT_WIDTH * 0.58, _CONTENT_WIDTH * 0.42])
    table.setStyle(TableStyle(commands))
    return table


def _grid_table(
    *,
    header: list[str],
    rows: list[list[str]],
    weights: list[float],
    right_columns: set[int],
    styles: dict[str, ParagraphStyle],
) -> Table:
    total_weight = sum(weights)
    col_widths = [_CONTENT_WIDTH * (weight / total_weight) for weight in weights]
    header_row = [
        _p(title, styles["headRight"] if index in right_columns else styles["headLeft"])
        for index, title in enumerate(header)
    ]
    body_rows = [
        [
            _p(cell, styles["cellRight"] if index in right_columns else styles["cellLeft"])
            for index, cell in enumerate(row)
        ]
        for row in rows
    ]
    table = Table([header_row, *body_rows], colWidths=col_widths, repeatRows=1)
    commands: list[tuple[Any, ...]] = [
        ("BACKGROUND", (0, 0), (-1, 0), _BRAND_LIGHT),
        ("BOX", (0, 0), (-1, -1), 0.5, _BORDER),
        ("INNERGRID", (0, 0), (-1, -1), 0.35, _BORDER),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 3.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
    ]
    for row_index in range(2, len(body_rows) + 1, 2):
        commands.append(("BACKGROUND", (0, row_index), (-1, row_index), _ROW_ALT))
    table.setStyle(TableStyle(commands))
    return table


def _add_section(
    story: list[Any],
    title: str,
    blocks: list[Any],
    styles: dict[str, ParagraphStyle],
) -> None:
    if not blocks:
        return
    story.append(Spacer(1, 4.5 * mm))
    story.append(_section_heading(title, styles))
    story.append(Spacer(1, 2 * mm))
    for index, block in enumerate(blocks):
        if index > 0:
            story.append(Spacer(1, 1.8 * mm))
        story.append(block)


# --------------------------------------------------------------------------- #
# Public API
# --------------------------------------------------------------------------- #
def render_monthly_report_pdf(payload: dict[str, Any]) -> bytes:
    """Render a persisted monthly report payload as a formatted PDF document."""
    data = payload if isinstance(payload, dict) else {}
    report_meta = _as_dict(data.get("report"))
    period = _as_dict(report_meta.get("period"))
    business_name = _clean(report_meta.get("business_name")) or "Smart Retail Management"
    period_label = _period_label(period)
    title = _clean(report_meta.get("title")) or (
        f"Monthly Report - {period_label}" if period_label else "Monthly Report"
    )
    currency = _clean(report_meta.get("currency")) or "TZS"
    generated_at = _fmt_datetime(report_meta.get("generated_at"))
    timezone_name = _clean(period.get("timezone"))
    styles = _styles()

    subtitle_lines: list[str] = [business_name]
    if period_label:
        period_line = f"Period: {period_label}"
        if timezone_name:
            period_line = f"{period_line} ({timezone_name})"
        subtitle_lines.append(period_line)
    if generated_at:
        subtitle_lines.append(f"Generated: {generated_at}")
    subtitle_lines.append(f"Currency: {currency}")

    story: list[Any] = [
        _header_table(title, subtitle_lines, styles),
        Spacer(1, 5 * mm),
        _kpi_table(data, currency, styles),
    ]

    # Sales summary
    sales = _as_dict(data.get("sales"))
    sales_rows = _compact(
        [
            _kv_money(sales, "gross_sales", "Gross sales", currency),
            _kv_money(sales, "discounts", "Discounts", currency),
            _kv_money(sales, "refunds", "Refunds", currency),
            _kv_money(sales, "voids", "Voids", currency),
            _kv_money(sales, "net_sales", "Net sales", currency, emphasis=True),
            _kv_int(sales, "completed_transactions", "Completed transactions"),
            _kv_int(sales, "refunded_transactions", "Refunded transactions"),
            _kv_int(sales, "voided_transactions", "Voided transactions"),
            _kv_int(sales, "draft_transactions", "Draft transactions"),
        ]
    )
    if sales_rows:
        _add_section(story, "Sales Summary", [_kv_table(sales_rows, styles)], styles)

    # Profitability
    profitability = _as_dict(data.get("profitability"))
    profitability_rows = _compact(
        [
            _kv_money(profitability, "net_sales", "Net sales", currency),
            _kv_money(profitability, "cost_of_goods_sold", "Cost of goods sold", currency),
            _kv_money(
                profitability,
                "estimated_gross_margin",
                "Estimated gross margin",
                currency,
                emphasis=True,
            ),
        ]
    )
    if profitability_rows:
        blocks: list[Any] = [_kv_table(profitability_rows, styles)]
        cost_basis = _clean(profitability.get("cost_basis"))
        if cost_basis:
            blocks.append(_p(cost_basis, styles["note"]))
        _add_section(story, "Profitability", blocks, styles)

    # Payments
    payments = _as_dict(data.get("payments"))
    payment_rows = _compact(
        [
            _kv_money(payments, "confirmed_total", "Confirmed total", currency, emphasis=True),
            _kv_money(payments, "pending_total", "Pending total", currency),
        ]
    )
    payment_lines = _as_list(payments.get("by_method_and_status"))
    payment_blocks: list[Any] = []
    if payment_rows:
        payment_blocks.append(_kv_table(payment_rows, styles))
    if payment_lines:
        payment_blocks.append(
            _grid_table(
                header=["Method", "Status", "Transactions", "Amount"],
                rows=[
                    [
                        _humanize(item.get("method")),
                        _humanize(item.get("status")),
                        _fmt_int(item.get("transaction_count")),
                        _fmt_money(item.get("total_amount"), currency),
                    ]
                    for item in payment_lines
                ],
                weights=[0.30, 0.22, 0.18, 0.30],
                right_columns={2, 3},
                styles=styles,
            )
        )
    _add_section(story, "Payments", payment_blocks, styles)

    # Stock & inventory
    stock = _as_dict(data.get("stock"))
    if stock:
        movements = _as_dict(stock.get("movements_in_period"))
        movement_rows = _compact(
            [
                _kv_qty(movements, "receipts_base_qty", "Receipts (base units)"),
                _kv_qty(movements, "sales_deductions_base_qty", "Sales deductions (base units)"),
                _kv_qty(movements, "adjustments_net_base_qty", "Adjustments net (base units)"),
                _kv_qty(movements, "refunds_base_qty", "Refunds (base units)"),
                _kv_qty(movements, "voids_base_qty", "Voids (base units)"),
            ]
        )
        by_type = _as_list(movements.get("by_type"))
        closing = _as_list(stock.get("closing_snapshot"))
        stock_blocks: list[Any] = []
        if movement_rows:
            stock_blocks.append(_kv_table(movement_rows, styles))
        if by_type:
            stock_blocks.append(
                _grid_table(
                    header=["Movement type", "Count", "Net base quantity"],
                    rows=[
                        [
                            _humanize(item.get("movement_type")),
                            _fmt_int(item.get("movement_count")),
                            _fmt_qty(item.get("net_base_quantity_delta")),
                        ]
                        for item in by_type
                    ],
                    weights=[0.52, 0.18, 0.30],
                    right_columns={1, 2},
                    styles=styles,
                )
            )
        if closing:
            stock_blocks.append(
                _grid_table(
                    header=["Product", "Closing quantity", "Unit", "Estimated value"],
                    rows=[
                        [
                            _clean(item.get("product_name")) or "-",
                            _fmt_qty(item.get("base_quantity")),
                            _clean(item.get("base_unit_symbol")) or "-",
                            _fmt_money(item.get("estimated_value"), currency),
                        ]
                        for item in closing
                    ],
                    weights=[0.46, 0.18, 0.12, 0.24],
                    right_columns={1, 3},
                    styles=styles,
                )
            )
        valuation_note = _clean(stock.get("valuation_note"))
        if valuation_note:
            stock_blocks.append(_p(valuation_note, styles["note"]))
        if not stock_blocks:
            stock_blocks.append(
                _p(
                    "No stock movement or balance data was recorded for this period.",
                    styles["note"],
                )
            )
        _add_section(story, "Stock & Inventory", stock_blocks, styles)

    # Top selling products
    top_products = _as_list(data.get("top_selling_products"))
    if top_products:
        _add_section(
            story,
            "Top Selling Products",
            [
                _grid_table(
                    header=["Product", "Quantity sold", "Base quantity", "Revenue"],
                    rows=[
                        [
                            _clean(item.get("product_name")) or "-",
                            _fmt_qty(item.get("quantity_sold")),
                            _fmt_qty(item.get("base_quantity_sold")),
                            _fmt_money(item.get("revenue"), currency),
                        ]
                        for item in top_products
                    ],
                    weights=[0.46, 0.18, 0.16, 0.20],
                    right_columns={1, 2, 3},
                    styles=styles,
                )
            ],
            styles,
        )

    # Category performance
    categories = _as_list(data.get("category_performance"))
    if categories:
        _add_section(
            story,
            "Category Performance",
            [
                _grid_table(
                    header=["Category", "Base quantity sold", "Revenue"],
                    rows=[
                        [
                            _clean(item.get("category_name")) or "-",
                            _fmt_qty(item.get("base_quantity_sold")),
                            _fmt_money(item.get("revenue"), currency),
                        ]
                        for item in categories
                    ],
                    weights=[0.50, 0.22, 0.28],
                    right_columns={1, 2},
                    styles=styles,
                )
            ],
            styles,
        )

    # Purchases
    purchases = _as_dict(data.get("purchases"))
    if purchases:
        purchase_rows = _compact(
            [
                _kv_int(purchases, "purchase_count", "Purchase orders"),
                _kv_money(purchases, "total_cost", "Total purchases", currency, emphasis=True),
            ]
        )
        supplier_rows = _as_list(purchases.get("by_supplier"))
        purchase_blocks: list[Any] = []
        if purchase_rows:
            purchase_blocks.append(_kv_table(purchase_rows, styles))
        if supplier_rows:
            purchase_blocks.append(
                _grid_table(
                    header=["Supplier", "Orders", "Total cost"],
                    rows=[
                        [
                            _clean(item.get("supplier_name")) or "-",
                            _fmt_int(item.get("purchase_count")),
                            _fmt_money(item.get("total_cost"), currency),
                        ]
                        for item in supplier_rows
                    ],
                    weights=[0.56, 0.16, 0.28],
                    right_columns={1, 2},
                    styles=styles,
                )
            )
        if not purchase_blocks:
            purchase_blocks.append(
                _p("No purchases were recorded for this period.", styles["note"])
            )
        _add_section(story, "Purchases", purchase_blocks, styles)

    # Expenses
    expenses = _as_dict(data.get("expenses"))
    if expenses:
        expense_rows = _compact(
            [
                _kv_int(expenses, "expense_count", "Recorded expenses"),
                _kv_money(expenses, "total_amount", "Total expenses", currency, emphasis=True),
            ]
        )
        expense_categories = _as_list(expenses.get("by_category"))
        expense_blocks: list[Any] = []
        if expense_rows:
            expense_blocks.append(_kv_table(expense_rows, styles))
        if expense_categories:
            expense_blocks.append(
                _grid_table(
                    header=["Category", "Expenses", "Total amount"],
                    rows=[
                        [
                            _clean(item.get("category_name")) or "Uncategorised",
                            _fmt_int(item.get("expense_count")),
                            _fmt_money(item.get("total_amount"), currency),
                        ]
                        for item in expense_categories
                    ],
                    weights=[0.56, 0.16, 0.28],
                    right_columns={1, 2},
                    styles=styles,
                )
            )
        if not expense_blocks:
            expense_blocks.append(
                _p("No expenses were recorded for this period.", styles["note"])
            )
        _add_section(story, "Expenses", expense_blocks, styles)

    # Employee activity
    employees = _as_list(data.get("employee_activity"))
    if employees:
        _add_section(
            story,
            "Employee Activity",
            [
                _grid_table(
                    header=[
                        "Employee",
                        "Sales",
                        "Gross sales",
                        "Discounts",
                        "Net sales",
                        "Voids",
                        "Refunds",
                    ],
                    rows=[
                        [
                            _clean(item.get("employee_name")) or "-",
                            _fmt_int(item.get("sales_count")),
                            _fmt_money(item.get("gross_sales"), currency),
                            _fmt_money(item.get("discounts_total"), currency),
                            _fmt_money(item.get("net_sales"), currency),
                            _fmt_int(item.get("void_count")),
                            _fmt_int(item.get("refund_count")),
                        ]
                        for item in employees
                    ],
                    weights=[0.24, 0.07, 0.17, 0.14, 0.19, 0.095, 0.095],
                    right_columns={1, 2, 3, 4, 5, 6},
                    styles=styles,
                )
            ],
            styles,
        )

    # Exception summary
    exceptions = _as_dict(data.get("exception_summary"))
    if exceptions:
        preferred_order = [
            "voided_sales",
            "refunded_sales",
            "discounted_sales",
            "stock_adjustments",
            "sync_conflicts",
            "failed_or_expired_payments",
        ]
        ordered_keys = [key for key in preferred_order if key in exceptions]
        ordered_keys.extend(key for key in exceptions if key not in preferred_order)
        exception_rows = [
            (_humanize(key), _fmt_int(exceptions.get(key)), False) for key in ordered_keys
        ]
        _add_section(
            story, "Exception Summary", [_kv_table(exception_rows, styles)], styles
        )

    if len(story) <= 3:
        story.append(Spacer(1, 4 * mm))
        story.append(
            _p("No report data was available for this period.", styles["note"])
        )

    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=_PAGE_MARGIN_X,
        rightMargin=_PAGE_MARGIN_X,
        topMargin=_PAGE_MARGIN_TOP,
        bottomMargin=_PAGE_MARGIN_BOTTOM,
        title=title,
        author=business_name,
        subject=f"Monthly report - {period_label}" if period_label else "Monthly report",
        creator="Smart Retail Management",
    )
    footer_left = f"{business_name} - Monthly Report"

    def _make_canvas(*args: Any, **kwargs: Any) -> _NumberedCanvas:
        return _NumberedCanvas(*args, footer_left=footer_left, **kwargs)

    document.build(story, canvasmaker=_make_canvas)
    return buffer.getvalue()
