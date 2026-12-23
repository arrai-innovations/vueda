"""Build VUEDA mockup pages from the kit's parts, in Python 3.10 or newer.

The parts in parts.json are cut from the snapshots by the same build that
writes the snapshots and the stylesheet, so their class names always match
assets/vueda-mockups.css. Build pages from these helpers instead of copying
markup by hand.

Every helper returns Markup. A plain str argument is text, and the helpers
escape it. Wrap trusted HTML in Markup to pass it through unchanged.

    import sys
    sys.path.insert(0, "<path to the skill>/scripts")
    import vueda_mockups as vm

    body = vm.field("name", "Name", vm.text_input("name", "Mara"), required=True)
    html = vm.page(vm.form_view("Update supplier", "Mara Tani", body), title="Supplier")
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from collections.abc import Mapping
from collections.abc import Sequence
from html import escape
from pathlib import Path


SKILL_DIR = Path(__file__).resolve().parent.parent
STYLESHEET = SKILL_DIR / "assets" / "vueda-mockups.css"
PARTS = json.loads((Path(__file__).resolve().parent / "parts.json").read_text(encoding="utf-8"))
_TOKEN = re.compile(r"\{\{(\w+)\}\}")
_WIDGET_ROOT = re.compile(r'(<[a-z]+\b[^>]*\bdata-qa="widget-[^"]*")')


class Markup(str):
    """HTML that the helpers insert without escaping."""


Content = str | Markup | Iterable[str | Markup] | None


def _html(value: Content) -> Markup:
    """Return value as HTML: escape text, keep Markup, and join a sequence."""
    if value is None:
        return Markup("")
    if isinstance(value, Markup):
        return value
    if isinstance(value, str):
        return Markup(escape(value))
    return Markup("".join(_html(item) for item in value))


def _fill(template: str, **values: Content) -> Markup:
    """Replace every {{token}} in template. A token with no value raises KeyError."""

    def replace(match: re.Match) -> str:
        name = match.group(1)
        if name not in values:
            raise KeyError(f"No value for {{{{{name}}}}}")
        return _html(values[name])

    return Markup(_TOKEN.sub(replace, template))


def _attrs(**attributes: str | None) -> Markup:
    """Render attributes, skipping those whose value is None."""
    return Markup(
        " ".join(
            f'{name.replace("_", "-")}="{escape(value)}"' for name, value in attributes.items() if value is not None
        )
    )


def _invalid(widget: Markup) -> Markup:
    """Mark a widget's root element aria-invalid, where VUEDA marks it."""
    marked, count = _WIDGET_ROOT.subn(r'\1 aria-invalid="true"', widget, count=1)
    if not count:
        raise ValueError('The widget has no element with a data-qa="widget-..." attribute to mark invalid.')
    return Markup(marked)


# Page and views ------------------------------------------------------------


def page(body: Content, title: str = "Mockup", stylesheet: str | Path | None = None, dark: bool = False) -> Markup:
    """A complete HTML document around body, built from the kit's page.html.

    stylesheet is the href of vueda-mockups.css. It defaults to the kit's own
    copy as a file:// URL, which works on this machine only. Pass a relative
    path when the page moves with a copy of the assets folder.
    """
    href = stylesheet if stylesheet is not None else STYLESHEET.as_uri()
    html = (SKILL_DIR / "page.html").read_text(encoding="utf-8")
    html = html.replace('href="assets/vueda-mockups.css"', f'href="{escape(str(href))}"')
    html = re.sub(r"<title>.*?</title>", f"<title>{escape(title)}</title>", html, count=1)
    if dark:
        html = html.replace('<html lang="en">', '<html lang="en" class="dark">', 1)
    return Markup(html.replace("<!-- Paste a view from snapshots/ here. -->", _html(body), 1))


def form_view(
    title: str,
    record: str,
    body: Content,
    actions: Content = None,
    title_actions: Content = None,
    secondary: Content = None,
) -> Markup:
    """A create or update view: title row, sticky action bar, record name, and fields.

    actions defaults to an Update button and a Delete button.
    """
    if actions is None:
        actions = [button("Update", "primary", "fill"), button("Delete", "destructive", "fill")]
    return _fill(
        PARTS["views"]["form"],
        title=title,
        record=record,
        body=body,
        actions=actions,
        title_actions=title_actions,
        secondary=secondary,
    )


def read_view(title: str, record: str, body: Content, actions: Content = None, title_actions: Content = None) -> Markup:
    """A read view: title row, sticky action bar, record name, and read-only fields."""
    return _fill(
        PARTS["views"]["read"], title=title, record=record, body=body, actions=actions, title_actions=title_actions
    )


def list_view(
    title: str,
    grid_html: Content,
    title_actions: Content = None,
    sort: Sequence[tuple[str, bool]] = (),
    shown: int | None = None,
    total: int | None = None,
) -> Markup:
    """A list view in the table layout, with its toolbar and pagination bar.

    sort lists (label, descending) pairs for the sort chips. With no sort, the
    view shows no constraints bar. shown and total set the "Showing 1 to N of
    M" text.
    """
    chips = [_sort_chip(label, descending) for label, descending in sort]
    constraints = _fill(PARTS["list"]["constraints"], chips=chips) if chips else None
    shown_text = f"1 to {shown}" if shown is not None else "1 to 0"
    return _fill(
        PARTS["views"]["list"],
        title=title,
        title_actions=title_actions,
        constraints=constraints,
        grid=grid_html,
        range=shown_text,
        total=str(total if total is not None else shown or 0),
    )


def _sort_chip(label: str, descending: bool) -> Markup:
    direction = "descending" if descending else "ascending"
    other = "ascending" if descending else "descending"
    return _fill(
        PARTS["list"]["sort_chip"],
        label=label,
        aria_label=f"Sort {label} {other} (currently {direction})",
        rotate=Markup("" if descending else " rotate-180"),
    )


# Fields --------------------------------------------------------------------


def field(name: str, label: str, widget: Content, required: bool = False, error: str | None = None) -> Markup:
    """A form field: label, widget, and an optional validation message.

    error marks the widget aria-invalid and shows the message below it.
    """
    widget_html = _html(widget)
    message = None
    if error:
        widget_html = _invalid(widget_html)
        message = _fill(PARTS["field_message"], message=error)
    return _fill(
        PARTS["field"],
        name=name,
        label=label,
        required=Markup(PARTS["required_marker"]) if required else None,
        widget=widget_html,
        message=message,
    )


def read_field(name: str, label: str, value: Content) -> Markup:
    """A read view field. A text value shows in the read-only display."""
    widget = value if isinstance(value, Markup) else read_only(value)
    return _fill(PARTS["read_field"], name=name, label=label, required=None, widget=widget, message=None)


# Form layout ---------------------------------------------------------------

FULL_WIDTH = 12
SPANS = (3, 4, 6, 8, 9, FULL_WIDTH)
"""The column spans, out of twelve, that FormGrid gives a field once the form is 768 px wide."""

Cell = Content | tuple[Content, int]


def section(title: str, cells: Iterable[Cell], aside: str | None = None) -> Markup:
    """A titled form section, with its fields in a twelve-column grid.

    Each cell is a field from field or read_field, which takes the full
    width, or a (field, span) pair. span is one of SPANS. While the form is
    narrower than 768 px, every field takes the full width. aside is a short note at the end of
    the title row. Pass the sections as the body of form_view or read_view.
    """
    rendered = []
    for cell in cells:
        has_span = isinstance(cell, tuple) and isinstance(cell[-1], int) and not isinstance(cell[-1], bool)
        content, span = cell if has_span else (cell, FULL_WIDTH)
        if span not in SPANS:
            raise ValueError(f"span must be one of {SPANS}, not {span}")
        if span == FULL_WIDTH:
            rendered.append(_fill(PARTS["layout"]["full_cell"], field=content))
        else:
            rendered.append(_fill(PARTS["layout"]["cell"], span=str(span), field=content))
    return _fill(
        PARTS["layout"]["section"],
        title=title,
        aside=_fill(PARTS["layout"]["section_aside"], aside=aside) if aside else None,
        body=_fill(PARTS["layout"]["grid"], cells=rendered),
    )


# Widgets -------------------------------------------------------------------


def text_input(name: str, value: str = "", required: bool = False) -> Markup:
    return _fill(
        PARTS["widgets"]["text_input"], name=name, value=value, attrs=_attrs(aria_required="true" if required else None)
    )


def number_input(name: str, value: int | float | str = "") -> Markup:
    """A number input with decrease and increase buttons, as an integer or float field shows."""
    return _fill(PARTS["widgets"]["number_input"], name=name, value=str(value), attrs=None)


def decimal_input(name: str, value: str = "") -> Markup:
    """A text input for a decimal field. Pass the value with the field's decimal places, such as "1.50"."""
    return _fill(PARTS["widgets"]["decimal_input"], name=name, value=value, attrs=None)


def textarea(name: str, value: str = "") -> Markup:
    return _fill(PARTS["widgets"]["textarea"], name=name, value=value, attrs=None)


def select(value: str) -> Markup:
    """A select dropdown showing the chosen label."""
    return _fill(PARTS["widgets"]["select"], value=value, attrs=None)


def toggle(on: bool = False, true_label: str = "Yes", false_label: str = "No") -> Markup:
    """A boolean toggle with the word for its value beside the switch."""
    return _fill(
        PARTS["widgets"]["toggle"],
        checked="true" if on else "false",
        state="checked" if on else "unchecked",
        word=true_label if on else false_label,
    )


def date(year: int, month: int, day: int) -> Markup:
    """A date field, shown month / day / year as in the default locale."""
    return _fill(PARTS["widgets"]["date"], month=str(month), day=str(day), year=str(year), attrs=None)


def combobox(*labels: str) -> Markup:
    """A combobox for a relation or a many-valued choice field, showing the chosen labels."""
    return _fill(PARTS["widgets"]["combobox"], value=", ".join(labels), attrs=None)


def radio_group(options: Sequence[tuple[str, str]], checked: str | None = None) -> Markup:
    """A radio group. options lists (value, label) pairs; checked names a value."""
    items = [
        _fill(
            PARTS["widgets"]["radio_option_checked" if value == checked else "radio_option"], value=value, label=label
        )
        for value, label in options
    ]
    return _fill(PARTS["widgets"]["radio_group"], options=items)


def checkbox(label: str) -> Markup:
    """An unchecked checkbox. label is its accessible name. The kit has no checked example."""
    return _fill(PARTS["widgets"]["checkbox"], label=label, attrs=None)


def read_only(value: Content) -> Markup:
    """The read-only display that read views and read-only form fields use."""
    return _fill(PARTS["widgets"]["read_only"], value=value)


def button(label: str, tone: str = "neutral", emphasis: str = "outline", size: str = "default") -> Markup:
    """A text button. The kit has the tone, emphasis, and size combinations in buttons()."""
    key = f"{tone}/{emphasis}/{size}"
    if key not in PARTS["buttons"]:
        raise KeyError(f"The kit has no {key} button. Available: {', '.join(buttons())}")
    return _fill(PARTS["buttons"][key], label=label, attrs=None)


def buttons() -> list:
    """The tone/emphasis/size keys that button() accepts."""
    return list(PARTS["buttons"])


# Grids ---------------------------------------------------------------------

Columns = Sequence[tuple[str, str]]


def _grid(kind: str, columns: Columns, rows: Iterable[Sequence[Content]], key_prefix: str = "") -> Markup:
    parts = PARTS[kind]
    headers = [_fill(parts["header"], key=f"{key_prefix}{key}", label=label) for key, label in columns]
    body = []
    for row in rows:
        cells = [_fill(parts["cell"], key=f"{key_prefix}{key}", value=value) for (key, _), value in zip(columns, row)]
        body.append(_fill(parts["row"], cells=cells))
    return _fill(parts["grid"], headers=headers, rows=body)


def grid(columns: Columns, rows: Iterable[Sequence[Content]]) -> Markup:
    """A list table. columns lists (field name, label) pairs; each row lists cell values."""
    return _grid("list", columns, rows)


def inline_rows(
    name: str,
    label: str,
    columns: Columns,
    rows: Iterable[Sequence[Content]],
    errors: Mapping[tuple[int, str], str] | None = None,
    actions: Content = None,
) -> Markup:
    """A tabular inline fieldset: a related model's rows, edited in a table.

    Each cell value is a widget (Markup) or text, which shows read-only.
    errors maps (row index, field name) to a validation message. The cells
    align to the top, so a message adds height below its input. actions
    defaults to the fieldset's Create button.
    """
    errors = errors or {}
    wrapped = []
    for index, row in enumerate(rows):
        cells = []
        for (key, _), value in zip(columns, row):
            widget = value if isinstance(value, Markup) else read_only(value)
            message = None
            if (index, key) in errors:
                widget = _invalid(widget)
                message = _fill(PARTS["field_message"], message=errors[(index, key)])
            cells.append(_fill(PARTS["inline"]["field"], name=f"{name}[{index}].{key}", widget=widget, message=message))
        wrapped.append(cells)
    unknown = set(errors) - {(i, key) for i in range(len(wrapped)) for key, _ in columns}
    if unknown:
        raise KeyError(f"errors names cells that the rows do not have: {sorted(unknown)}")
    table = _grid("inline", columns, wrapped, key_prefix=f"{name}.")
    if actions is None:
        actions = Markup(PARTS["inline"]["create_button"])
    return _fill(PARTS["inline"]["field_set"], label=label, actions=actions, grid=table)


# Annotations ---------------------------------------------------------------


def custom(note: str, body: Content, show: bool = True) -> Markup:
    """Mark a region that VUEDA does not render through configuration.

    The dashed box tells reviewers that the region needs custom code. Pass
    show=False to render the body alone, for a version that hides the cost.
    """
    if not show:
        return _html(body)
    return Markup(
        '<div class="border-2 border-dashed rounded-sm p-3 bg-warning/10" data-mockup="custom">'
        f'<div class="text-xs uppercase tracking-wide font-semibold text-warning mb-2">Custom: {escape(note)}</div>'
        f"{_html(body)}</div>"
    )
