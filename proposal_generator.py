import math
import os
import re
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)

BASE_DIR = Path(__file__).resolve().parent

# Absolute, so the folder does not depend on where Streamlit was started.
DEFAULT_OUTPUT_DIR = BASE_DIR / "generated_proposals"

# The section titles requested in ai_proposal.py become PDF headings.
_SECTION_TITLES = {
    "executive summary",
    "understanding of customer requirements",
    "proposed ai solution",
    "project scope and deliverables",
    "implementation approach",
    "project timeline",
    "investment and payment terms",
    "assumptions and exclusions",
    "next steps",
}


def _company_name():
    return os.getenv("COMPANY_NAME", "P&MA AI Systems")


def _contact_email():
    return os.getenv("CONTACT_EMAIL", "muhabatali762@gmail.com")


def _clean_line(line):
    """Remove Markdown the model may have added. Returns '' for blank or
    horizontal-rule lines."""
    text = str(line).strip()
    text = re.sub(r"^#{1,6}\s*", "", text)
    text = text.replace("**", "").replace("__", "").strip()

    if re.fullmatch(r"[-_*=\s]{3,}", text):
        return ""

    return re.sub(r"^[*-]\s+", "\u2022 ", text)


def _is_section_heading(text):
    title = re.sub(r"^\d+[.)]\s*", "", text).strip().rstrip(":").strip().lower()
    return title in _SECTION_TITLES


def create_proposal_pdf(
    customer,
    proposal_text,
    price,
    currency,
    timeline,
    output_dir=None
):
    """
    Create a professional proposal PDF and return its file path.
    """

    currency = str(currency or "").upper()

    if currency not in ("PKR", "USD"):
        raise ValueError("Currency must be PKR or USD.")

    price = float(price)

    if not math.isfinite(price) or price <= 0:
        raise ValueError(
            "Proposal price must be a finite number greater than zero."
        )

    if proposal_text is None or not str(proposal_text).strip():
        raise ValueError("Proposal content cannot be empty.")

    company = _company_name()
    contact_email = _contact_email()

    output_path = Path(output_dir) if output_dir else DEFAULT_OUTPUT_DIR
    output_path.mkdir(parents=True, exist_ok=True)

    customer_name = str(
        customer.get("customer_name") or "Customer"
    )

    business_name = str(
        customer.get("business_name") or "Business"
    )

    safe_name = "".join(
        character for character in customer_name
        if character.isalnum() or character in (" ", "_", "-")
    ).strip().replace(" ", "_") or "Customer"

    filename = (
        f"PMA_Proposal_{safe_name}_"
        f"{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
    )

    filepath = str(output_path / filename)

    document = SimpleDocTemplate(
        filepath,
        pagesize=A4,
        rightMargin=0.65 * inch,
        leftMargin=0.65 * inch,
        topMargin=0.65 * inch,
        bottomMargin=0.65 * inch,
        title=f"Project Proposal - {company}",
        author=company
    )

    styles = getSampleStyleSheet()

    styles.add(ParagraphStyle(
        name="CompanyTitle",
        parent=styles["Title"],
        fontSize=23,
        leading=28,
        textColor=colors.HexColor("#172554"),
        alignment=TA_CENTER,
        spaceAfter=6
    ))

    styles.add(ParagraphStyle(
        name="SectionHeading",
        parent=styles["Heading2"],
        fontSize=13,
        leading=17,
        textColor=colors.HexColor("#1D4ED8"),
        spaceBefore=12,
        spaceAfter=6
    ))

    styles.add(ParagraphStyle(
        name="ProposalBody",
        parent=styles["BodyText"],
        fontSize=9.5,
        leading=15,
        spaceAfter=7
    ))

    story = []

    story.append(Paragraph(escape(company.upper()), styles["CompanyTitle"]))
    story.append(Paragraph(
        "AI Automation | AI Agents | Business Solutions",
        styles["Normal"]
    ))
    story.append(Spacer(1, 22))

    story.append(Paragraph(
        "BUSINESS PROJECT PROPOSAL",
        styles["Heading1"]
    ))

    story.append(Paragraph(
        f"<b>Prepared for:</b> {escape(customer_name)}",
        styles["ProposalBody"]
    ))

    story.append(Paragraph(
        f"<b>Business:</b> {escape(business_name)}",
        styles["ProposalBody"]
    ))

    story.append(Paragraph(
        f"<b>Date:</b> {datetime.now().strftime('%d %B %Y')}",
        styles["ProposalBody"]
    ))

    story.append(Paragraph(
        f"<b>Estimated delivery:</b> {escape(str(timeline))}",
        styles["ProposalBody"]
    ))

    story.append(Spacer(1, 12))

    story.append(Paragraph(
        "Project Proposal",
        styles["SectionHeading"]
    ))

    for raw_line in str(proposal_text).split("\n"):
        line = _clean_line(raw_line)

        if not line:
            story.append(Spacer(1, 4))
            continue

        style_name = (
            "SectionHeading" if _is_section_heading(line) else "ProposalBody"
        )

        story.append(Paragraph(escape(line), styles[style_name]))

    story.append(Spacer(1, 12))

    story.append(Paragraph(
        "Project Investment",
        styles["SectionHeading"]
    ))

    formatted_price = f"{price:,.2f}"

    price_table = Table(
        [
            ["Project Price", f"{currency} {formatted_price}"]
        ],
        colWidths=[3.2 * inch, 2.5 * inch]
    )

    price_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#EFF6FF")),
        ("TEXTCOLOR", (0, 0), (-1, -1), colors.HexColor("#172554")),
        ("FONTNAME", (0, 0), (-1, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 11),
        ("BOX", (0, 0), (-1, -1), 0.8, colors.HexColor("#BFDBFE")),
        ("PADDING", (0, 0), (-1, -1), 12),
    ]))

    story.append(price_table)
    story.append(Spacer(1, 24))

    story.append(Paragraph(
        f"Thank you for considering {escape(company)}.",
        styles["ProposalBody"]
    ))

    story.append(Paragraph(
        f"Contact: {escape(contact_email)}",
        styles["ProposalBody"]
    ))

    story.append(Paragraph(
        f"{escape(company)} | Practical Business Results",
        styles["Normal"]
    ))

    document.build(story)

    return filepath
