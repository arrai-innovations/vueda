"""The vueda-mockups skill's Python helpers fill every kit part they use."""

import importlib.util
import re
from pathlib import Path

import pytest


SCRIPTS = Path(__file__).resolve().parents[3] / "skills" / "vueda-mockups" / "scripts"


def load(name):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


vm = load("vueda_mockups")
screenshot = load("screenshot")


def widgets():
    return {
        "widget-text-input": vm.text_input("name", "Mara"),
        "widget-number-input": vm.number_input("count", 3),
        "widget-text-textarea": vm.textarea("notes", "Hello"),
        "widget-select-dropdown": vm.select("Gold"),
        "widget-toggle": vm.toggle(True),
        "widget-date-field": vm.date(2026, 12, 14),
        "widget-combobox": vm.combobox("North America", "Europe"),
        "widget-radio-group": vm.radio_group([("a", "Standard"), ("b", "Expedited")], "b"),
        "widget-checkbox": vm.checkbox("Delete row 1 on save"),
        "widget-read-only-root": vm.read_only("Fixed"),
    }


def assert_filled(html):
    assert "{{" not in html
    assert "data-mockup-kit-attrs" not in html


@pytest.mark.parametrize("qa", list(widgets()))
def test_each_widget_fills_its_part(qa):
    html = widgets()[qa]
    assert f'data-qa="{qa}"' in html
    assert_filled(html)


def test_views_fill_every_token():
    body = vm.field("name", "Name", vm.text_input("name", "Mara"), required=True)
    for html in [
        vm.form_view("Update Supplier", "Mara", body),
        vm.read_view("Read Supplier", "Mara", vm.read_field("name", "Name", "Mara")),
        vm.list_view(
            "List Suppliers", vm.grid([("name", "Name")], [["Mara"]]), sort=[("Name", True)], shown=1, total=1
        ),
        vm.page(body, title="Supplier"),
    ]:
        assert_filled(html)


def test_text_is_escaped_and_markup_is_kept():
    html = vm.field("name", "<Name>", vm.Markup("<b>raw</b>"))
    assert "&lt;Name&gt;" in html
    assert "<b>raw</b>" in html


def test_field_error_marks_the_widget_and_shows_the_message():
    html = vm.field("count", "Count", vm.number_input("count", 650), error="Must be 500 or less.")
    assert re.search(r'data-qa="widget-number-input"[^>]*aria-invalid="true"', html)
    assert 'data-slot="field-message"' in html
    assert "Must be 500 or less." in html


def test_required_field_shows_the_marker():
    assert "text-destructive" in vm.field("name", "Name", vm.text_input("name"), required=True)
    assert "text-destructive" not in vm.field("name", "Name", vm.text_input("name"))


def test_inline_rows_name_cells_by_row_and_show_errors():
    html = vm.inline_rows(
        "lines",
        "Lines",
        [("quantity", "Quantity"), ("price", "Price")],
        [[vm.number_input("quantity", 48), "2.31"], [vm.number_input("quantity", 650), "0.59"]],
        errors={(1, "quantity"): "Must be 500 or less."},
    )
    assert_filled(html)
    assert 'data-field="lines[1].quantity"' in html
    assert 'data-header="lines.quantity"' in html
    assert html.count('aria-invalid="true"') == 1
    assert "Must be 500 or less." in html
    assert "Create" in html


def test_inline_rows_reject_an_error_for_a_missing_cell():
    with pytest.raises(KeyError):
        vm.inline_rows("lines", "Lines", [("quantity", "Quantity")], [["1"]], errors={(4, "quantity"): "No row 4"})


def test_button_names_the_available_combinations_for_an_unknown_one():
    assert "primary/fill/default" in vm.buttons()
    with pytest.raises(KeyError, match="primary/fill/default"):
        vm.button("Go", tone="primary", emphasis="ghost")


def test_buttons_render_enabled():
    for key in vm.buttons():
        tone, emphasis, size = key.split("/")
        assert "disabled" not in vm.button("Go", tone=tone, emphasis=emphasis, size=size), key


def test_custom_box_hides_when_show_is_false():
    assert 'data-mockup="custom"' in vm.custom("live totals", "Total")
    assert vm.custom("live totals", "Total", show=False) == "Total"


def test_hand_written_classes_exist_in_the_stylesheet():
    css = vm.STYLESHEET.read_text()
    html = vm.custom("note", "body")
    for token in re.search(r'class="([^"]+)"', html).group(1).split() + ["text-xs", "text-warning"]:
        escaped = re.escape(token).replace("/", "\\\\/")
        assert re.search(rf"\.{escaped}[{{:,. ]", css), token


def test_trim_reports_whether_pillow_is_available(tmp_path, monkeypatch):
    monkeypatch.setitem(__import__("sys").modules, "PIL", None)
    assert screenshot.trim(tmp_path / "missing.png") is False
