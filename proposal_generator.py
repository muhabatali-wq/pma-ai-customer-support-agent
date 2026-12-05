
import os
from datetime import datetime

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT, TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    KeepTogether
)
from xml.sax.saxutils import escape


def create_proposal_pdf(
    customer,
    proposal_text,
    price,
    currency,
    timeline,
    output_dir="generated_proposals"
):
    """
    Create a professional P&MA AI Systems proposal PDF.
    """

    currency = currency.upper()

    if currency not in ("PKR", "USD"):
        raise ValueError("Currency must be PKR or USD.")

    price = float(price)

    if price <= 0:
        raise ValueError("Proposal price must be greater than zero.")

    if not str(proposal_text).strip():
        raise ValueError("Proposal content cannot be empty.")

    os.makedirs(output_dir, exist_ok=True)

    customer_name = str(
        customer.get("customer_name") or "Customer"
    )

    business_name = str(
        customer.get("business_name") or "Business"
    )

    safe_name = "".join(
        character for character in customer_name
        if character.isalnum() or character in (" ", "_", "-")
    ).strip().replace(" ", "_")

    filename = (
        f"PMA_Proposal_{safe_name}_"
        f"{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
    )

    filepath = os.path.join(output_dir, filename)

    document = SimpleDocTemplate(
        filepath,
        pagesize=A4,
        rightMargin=0.65 * inch,
        leftMargin=0.65 * inch,
        topMargin=0.65 * inch,
        bottomMargin=0.65 * inch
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

    story.append(Paragraph("P&amp;MA AI SYSTEMS", styles["CompanyTitle"]))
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

    for section in proposal_text.split("\n"):
        section = section.strip()

        if not section:
            story.append(Spacer(1, 4))
            continue

        safe_section = escape(section)

        story.append(Paragraph(
            safe_section,
            styles["ProposalBody"]
        ))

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
        "Thank you for considering P&amp;MA AI Systems.",
        styles["ProposalBody"]
    ))

    story.append(Paragraph(
        "Contact: muhabatali762@gmail.com",
        styles["ProposalBody"]
    ))

    story.append(Paragraph(
        "P&amp;MA AI Systems | Practical Business Results",
        styles["Normal"]
    ))

    document.build(story)

    return filepath
