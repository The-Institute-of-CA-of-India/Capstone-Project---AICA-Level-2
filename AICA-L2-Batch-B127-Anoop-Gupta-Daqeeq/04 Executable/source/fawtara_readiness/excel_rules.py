"""House rules for every Excel workbook this project produces.

1. Results are live formulas with links back to the detail, so every number
   can be validated and reviewed.
2. Every sheet is print-ready: orientation, A4, fit to one page wide,
   centred with even margins, repeated header row, page numbers, and the
   file's save folder and name in the header.
"""

from openpyxl.styles import Font
from openpyxl.utils import get_column_letter

LINK_FONT = Font(color="0563C1", underline="single")


def print_setup(ws, landscape=True, title_rows="1:1", last_col=None, last_row=None):
    ws.page_setup.orientation = "landscape" if landscape else "portrait"
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_margins.left = ws.page_margins.right = 0.5
    ws.page_margins.top = ws.page_margins.bottom = 0.75
    ws.page_margins.header = ws.page_margins.footer = 0.3
    ws.print_options.horizontalCentered = True
    if title_rows:
        ws.print_title_rows = title_rows
    lc = last_col or get_column_letter(max(ws.max_column, 1))
    lr = last_row or max(ws.max_row, 1)
    ws.print_area = f"A1:{lc}{lr}"
    ws.oddHeader.left.text = "&8&Z&F"            # full save folder + file name
    ws.oddHeader.right.text = "&8&A"             # sheet name
    ws.oddFooter.center.text = "&8Page &P of &N"
    ws.oddFooter.right.text = "&8Printed &D &T"


def sheet_link(cell, sheet_name, target="A1", text=None):
    """Make a cell a clickable link to another sheet in the same workbook."""
    if text is not None:
        cell.value = text
    cell.hyperlink = f"#'{sheet_name}'!{target}"
    cell.font = LINK_FONT


def back_link(ws, summary="Summary", row=1):
    """'Back to Summary' link two columns right of the data."""
    c = ws.cell(row=row, column=ws.max_column + 2)
    sheet_link(c, summary, text="Back to Summary")
    return c


def col_of(columns, name):
    """Excel column letter of a DataFrame column written from A."""
    return get_column_letter(list(columns).index(name) + 1)
