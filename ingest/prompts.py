"""Extraction prompts. Never edit a prompt that has results: add a new ID instead."""

_RULES = """\
Rules:
1. Copy text exactly as printed: every number, sign, bracket, percentage, date, \
currency symbol, section number and reference number. Do not round, convert, \
calculate, correct or translate anything.
2. Follow the reading order. On a multi-column page, finish one column before \
starting the next.
3. Use #, ## and ### for headings as they appear on the page. Keep clause \
numbering such as 4.2 or (iii).
4. {table_rule}
5. Write a table's title and its unit line, such as "(₹ in crore)", directly \
above the table. Write its footnotes directly below it.
6. For a chart, give its title and then a table of the values printed on it. Do \
not estimate values that are not printed.
7. Write [illegible] in place of any text you cannot read. Never guess.
8. If the page has no content, output only [blank page].
Output only the transcription, with no introduction, comments or code fence."""

_PIPE_TABLES = (
    "Write every table as a Markdown pipe table with one row per printed row and "
    "the same number of cells in every row. Leave empty cells empty. If a header "
    "spans several columns, join it to each column header below it, for example "
    '"FY 2024-25 - Audited".'
)
_HTML_TABLES = (
    "Write every table as an HTML <table> using only <tr>, <th> and <td>, with "
    "rowspan and colspan for merged cells. Leave empty cells empty. Use Markdown "
    "for everything outside tables."
)

# md_v1 left "Interest earned (a)+(b)+(c)+(d)" empty on the SBI results page and moved
# its numbers, and those of the rows after it, down by one row.
_ROW_RULE = (
    " Read each row straight across: the numbers in a row belong to the label printed on "
    "the same line. Heading and total rows often have their own numbers, so do not leave "
    "them empty or move their numbers to another row. Leave shaded cells empty, and never "
    "copy a value into them from a neighbouring cell."
)

PROMPTS = {
    "md_v1": "Transcribe this whole document page into Markdown.\n\n"
    + _RULES.format(table_rule=_PIPE_TABLES),
    "md_v2": "Transcribe this whole document page into Markdown.\n\n"
    + _RULES.format(table_rule=_PIPE_TABLES + _ROW_RULE),
    # Ablation: pipe tables cannot express merged headers, HTML tables can.
    "html_tables_v1": "Transcribe this whole document page into Markdown, with tables in HTML.\n\n"
    + _RULES.format(table_rule=_HTML_TABLES),
}

STRIP_NOTE = "\n\nThis image is part {number} of {count} of the page, cut from top to bottom. Transcribe only what this part shows."
CONTINUED_TABLE_NOTE = """ If it begins with rows of a table that started in the part above, \
those rows use the columns below. Write this header first, then the rows:
{header}"""
