
def calculate_lead_score(lead):

    score = 0
    reasons = []

    intent = str(lead.get("intent") or "").upper()
    email = lead.get("email")
    phone = lead.get("phone")
    business_name = lead.get("business_name")
    requirement = str(lead.get("requirement") or "").lower()

    # Customer buying intent
    if intent == "ORDER":
        score += 30
        reasons.append("Customer has buying intent")

    # Contact information
    if email:
        score += 10
        reasons.append("Email available")

    if phone:
        score += 10
        reasons.append("Phone available")

    if business_name:
        score += 10
        reasons.append("Business name available")

    # Requirement detail
    if len(requirement) >= 40:
        score += 20
        reasons.append("Detailed customer requirement")

    # Valuable AI services
    keywords = [
        "ai website",
        "chatbot",
        "automation",
        "ecommerce",
        "artificial intelligence",
        "ai agent",
        "software"
    ]

    if any(keyword in requirement for keyword in keywords):
        score += 20
        reasons.append("Interested in AI services")

    score = min(score, 100)

    if score >= 70:
        priority = "High"
        recommendation = "Contact this customer as soon as possible."
    elif score >= 40:
        priority = "Medium"
        recommendation = "Follow up with this customer soon."
    else:
        priority = "Low"
        recommendation = "Nurture this lead and collect more information."

    return {
        "score": score,
        "priority": priority,
        "recommendation": recommendation,
        "reasons": reasons
    }
