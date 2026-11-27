"""Geração de relatórios pedagógicos em PDF (ReportLab) e Excel (OpenPyXL)."""
from io import BytesIO
from datetime import datetime
from typing import List, Optional

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


DISCLAIMER_TEXT = (
    "Nota Pedagógica e LGPD: A pontuação comportamental é instrumento exclusivo de acompanhamento "
    "educativo e socioemocional. Não integra nota curricular, aprovação, frequência ou histórico escolar."
)


def build_pdf_report(
    title: str,
    subtitle: str,
    summary_pairs: List[tuple],
    headers: List[str],
    rows: List[List[str]],
) -> bytes:
    """Gera um relatório PDF profissional e retorna os bytes."""
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=landscape(A4),
        leftMargin=28,
        rightMargin=28,
        topMargin=28,
        bottomMargin=28,
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "ReportTitle",
        parent=styles["Heading1"],
        fontSize=15,
        textColor=colors.HexColor("#1E3A5F"),
        spaceAfter=4,
    )
    sub_style = ParagraphStyle(
        "ReportSub",
        parent=styles["Normal"],
        fontSize=9.5,
        textColor=colors.HexColor("#475569"),
        spaceAfter=10,
    )
    cell_style = ParagraphStyle(
        "CellText",
        parent=styles["Normal"],
        fontSize=8,
        leading=10,
    )

    elements = [
        Paragraph(title, title_style),
        Paragraph(f"{subtitle} — Emitido em {datetime.now().strftime('%d/%m/%Y %H:%M')}", sub_style),
    ]

    if summary_pairs:
        sum_data = [[Paragraph(f"<b>{k}:</b> {v}", cell_style) for k, v in summary_pairs[i : i + 3]] for i in range(0, len(summary_pairs), 3)]
        sum_table = Table(sum_data, hAlign="LEFT")
        sum_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F1F5F9")),
                    ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                    ("INNERGRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#E2E8F0")),
                    ("PADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        elements.append(sum_table)
        elements.append(Spacer(1, 12))

    table_data = [[Paragraph(f"<b>{h}</b>", cell_style) for h in headers]]
    for r in rows:
        table_data.append([Paragraph(str(col or "-"), cell_style) for col in r])

    if len(table_data) == 1:
        table_data.append([Paragraph("Nenhum registro encontrado para os filtros informados.", cell_style)] + [""] * (len(headers) - 1))

    col_count = max(len(headers), 1)
    avail_width = landscape(A4)[0] - 56
    col_widths = [avail_width / col_count] * col_count

    tbl = Table(table_data, colWidths=col_widths, repeatRows=1)
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E3A5F")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("PADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    elements.append(tbl)
    elements.append(Spacer(1, 12))
    elements.append(Paragraph(f"<i>{DISCLAIMER_TEXT}</i>", sub_style))

    doc.build(elements)
    return buffer.getvalue()


def build_excel_report(
    title: str,
    summary_pairs: List[tuple],
    sheets: List[dict],
) -> bytes:
    """Gera um arquivo Excel (.xlsx) com aba de resumo e abas analíticas."""
    wb = Workbook()
    ws_sum = wb.active
    ws_sum.title = "Resumo"

    header_fill = PatternFill(start_color="1E3A5F", end_color="1E3A5F", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True, size=11)
    title_font = Font(color="1E3A5F", bold=True, size=14)

    ws_sum["A1"] = title
    ws_sum["A1"].font = title_font
    ws_sum["A2"] = f"Emitido em: {datetime.now().strftime('%d/%m/%Y %H:%M')}"
    ws_sum["A3"] = DISCLAIMER_TEXT

    row_idx = 5
    ws_sum.cell(row=row_idx, column=1, value="Indicador").font = header_font
    ws_sum.cell(row=row_idx, column=1).fill = header_fill
    ws_sum.cell(row=row_idx, column=2, value="Valor").font = header_font
    ws_sum.cell(row=row_idx, column=2).fill = header_fill
    row_idx += 1

    for k, v in summary_pairs:
        ws_sum.cell(row=row_idx, column=1, value=str(k))
        ws_sum.cell(row=row_idx, column=2, value=str(v))
        row_idx += 1

    ws_sum.column_dimensions["A"].width = 42
    ws_sum.column_dimensions["B"].width = 36

    for sheet in sheets:
        ws = wb.create_sheet(title=sheet["name"][:31])
        headers = sheet["headers"]
        rows = sheet["rows"]

        for col_idx, h in enumerate(headers, start=1):
            c = ws.cell(row=1, column=col_idx, value=h)
            c.font = header_font
            c.fill = header_fill
            c.alignment = Alignment(horizontal="left", vertical="center")

        for r_idx, r in enumerate(rows, start=2):
            for col_idx, val in enumerate(r, start=1):
                c = ws.cell(row=r_idx, column=col_idx, value=val)
                c.alignment = Alignment(wrap_text=True, vertical="top")

        for col_idx, h in enumerate(headers, start=1):
            max_len = max([len(str(h))] + [len(str(r[col_idx - 1])) for r in rows[:50]] if rows else [len(str(h))])
            ws.column_dimensions[ws.cell(row=1, column=col_idx).column_letter].width = min(max(max_len + 4, 14), 48)

    out = BytesIO()
    wb.save(out)
    return out.getvalue()
