
from ai_agent import client


def generate_ai_proposal(customer, project_price, currency, timeline):

    if currency not in ("PKR", "USD"):
        raise ValueError("Currency must be PKR or USD.")

    if float(project_price) <= 0:
        raise ValueError("Price must be greater than zero.")

    customer_name = customer.get("customer_name") or "Customer"
    business_name = customer.get("business_name") or "Business"
    business_type = customer.get("business_type") or "Not provided"
    requirement = customer.get("requirement") or "Not provided"

    prompt = f"""
You are a professional business proposal writer for P&MA AI Systems.

Create a professional project proposal using ONLY the customer information below.

CUSTOMER INFORMATION:
Customer: {customer_name}
Business: {business_name}
Business Type: {business_type}
Requirements: {requirement}

APPROVED COMMERCIAL TERMS:
Price: {currency} {float(project_price):,.2f}
Delivery Timeline: {timeline}

Write these sections:

1. Executive Summary
2. Understanding of Customer Requirements
3. Proposed AI Solution
4. Project Scope and Deliverables
5. Implementation Approach
6. Project Timeline
7. Investment and Payment Terms
8. Assumptions and Exclusions
9. Next Steps

RULES:
- Do not invent customer information.
- Do not invent features that are not supported by the requirements.
- Do not change the approved price or currency.
- Do not promise guaranteed business results.
- Do not invent testimonials, certifications or company achievements.
- Keep the proposal professional and realistic.
- Clearly identify assumptions where details are missing.
- Mention that payment milestones must be mutually agreed.
- Return readable plain text with section headings.
- Do not return JSON.
"""

    response = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=prompt
    )

    proposal = response.text

    if not proposal or not proposal.strip():
        raise ValueError("Gemini returned an empty proposal.")

    return proposal.strip()
