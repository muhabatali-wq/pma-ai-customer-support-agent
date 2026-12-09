from pathlib import Path

import pytest

import proposal_generator as pg

CUSTOMER = {"customer_name": "Ali Khan", "business_name": "Ali Traders"}
TEXT = "1. Executive Summary\nWe will build a chatbot.\n\n**Note:** prices are agreed."


def test_clean_line_strips_markdown():
    assert pg._clean_line("## 1. Executive Summary") == "1. Executive Summary"
    assert pg._clean_line("**Note:** text") == "Note: text"
    assert pg._clean_line("* item") == "\u2022 item"
    assert pg._clean_line("---") == ""
    assert pg._clean_line("   ") == ""


@pytest.mark.parametrize("text", [
    "1. Executive Summary",
    "Next Steps",
    "9) NEXT STEPS:",
    "7. Investment and Payment Terms",
])
def test_known_section_titles_are_headings(text):
    assert pg._is_section_heading(text)


def test_ordinary_sentence_is_not_a_heading():
    assert not pg._is_section_heading("We will deliver an AI chatbot.")


def test_default_output_dir_is_absolute():
    assert pg.DEFAULT_OUTPUT_DIR.is_absolute()


def test_creates_a_pdf_in_the_given_folder(tmp_path):
    path = pg.create_proposal_pdf(
        CUSTOMER, TEXT, 1500, "usd", "4 weeks", output_dir=str(tmp_path)
    )
    pdf = Path(path)
    assert pdf.parent == tmp_path
    assert pdf.suffix == ".pdf"
    assert pdf.read_bytes().startswith(b"%PDF")


@pytest.mark.parametrize("currency,price,text", [
    ("EUR", 1000, TEXT),
    (None, 1000, TEXT),
    ("USD", float("nan"), TEXT),
    ("USD", float("inf"), TEXT),
    ("USD", 0, TEXT),
    ("USD", -1, TEXT),
    ("USD", 1000, "   "),
    ("USD", 1000, None),
])
def test_invalid_input_raises_and_writes_nothing(tmp_path, currency, price, text):
    with pytest.raises(ValueError):
        pg.create_proposal_pdf(
            CUSTOMER, text, price, currency, "4 weeks", output_dir=str(tmp_path)
        )
    assert list(tmp_path.iterdir()) == []


def test_markup_in_text_and_names_does_not_break_the_pdf(tmp_path):
    customer = {"customer_name": "<b>Evil & Co", "business_name": "</i>X"}
    text = "<para><b>unclosed & <img src='x'>\n&lt;done"
    path = pg.create_proposal_pdf(
        customer, text, 100, "PKR", "2 weeks <i>", output_dir=str(tmp_path)
    )
    assert Path(path).read_bytes().startswith(b"%PDF")


def test_filename_cannot_escape_the_output_folder(tmp_path):
    customer = {"customer_name": "../../evil", "business_name": "X"}
    path = pg.create_proposal_pdf(
        customer, TEXT, 100, "PKR", "2 weeks", output_dir=str(tmp_path)
    )
    assert Path(path).parent == tmp_path
    assert ".." not in Path(path).name
