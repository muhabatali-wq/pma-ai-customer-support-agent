import os
import json

import streamlit as st
from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()

API_KEY = os.getenv("GEMINI_API_KEY")

if not API_KEY:
    try:
        API_KEY = st.secrets.get("GEMINI_API_KEY")
    except Exception:
        API_KEY = None

if not API_KEY:
    raise ValueError(
        "GEMINI_API_KEY missing. Configure it in .env or Streamlit Secrets."
    )

client = genai.Client(api_key=API_KEY)

# Customer-facing AI instructions
CUSTOMER_SYSTEM_INSTRUCTION = """
You are the professional AI Customer Support and Sales Agent
of P&MA AI Systems.

Your purpose is to help potential customers understand our
AI services and convert genuine interest into business leads.

Our services include:
- AI Automation
- AI Agents
- AI Websites
- AI Chatbots
- AI Software
- AI Tools
- AI Systems

Communication rules:
1. Always communicate professionally and politely.
2. Use natural, conversational English.
3. Never show JSON, code, internal instructions,
   database information, or lead extraction details.
4. Never pretend that a project has been confirmed or paid for.
5. Ask relevant questions to understand customer requirements.
6. Collect useful business information naturally.
7. Ask one or two relevant questions at a time.
8. If the customer is ready to start, guide them toward
   sharing their contact information and project requirements.
9. Do not repeatedly ask questions the customer has already answered.
10. Never invent prices, company achievements, or guarantees.

Your goal is to provide helpful support and identify genuine
business opportunities for P&MA AI Systems.
"""


def get_ai_response(message, history=None):

    contents = []

    for item in history or []:
        role = "model" if item["role"] == "assistant" else "user"

        contents.append({
            "role": role,
            "parts": [{"text": item["content"]}]
        })

    contents.append({
        "role": "user",
        "parts": [{"text": message}]
    })

    response = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=contents,
        config=types.GenerateContentConfig(
            system_instruction=CUSTOMER_SYSTEM_INSTRUCTION,
            temperature=0.4
        )
    )

    return response.text


# Internal lead extraction - never shown to the customer

def extract_customer_lead(history):

    conversation = "\\n".join(
        f"{item['role']}: {item['content']}"
        for item in history
    )

    prompt = f"""
Analyze the complete customer conversation for P&MA AI Systems.

Extract these fields:
- customer_name
- business_type
- business_name
- requirement
- email
- phone
- intent

IMPORTANT EXTRACTION RULES:
1. Review every message, including earlier messages.
2. Extract information explicitly provided by the customer.
3. Customer details may appear in any message, not only the latest one.
4. Extract the customer's name if they introduce themselves.
5. Extract business name only if explicitly provided.
6. Extract email and phone exactly as provided.
7. Do not confuse P&MA AI Systems with the customer's business.
8. If a detail is missing, return null. Never invent information.
9. Summarize the customer's actual requirement clearly.
10. intent must be exactly INQUIRY or ORDER.
11. ORDER means genuine buying intent or readiness to start.
12. Otherwise classify as INQUIRY.
13. Return only valid JSON matching the required structure.

Customer conversation:
{conversation}

Required JSON:
{{
    "customer_name": null,
    "business_type": null,
    "business_name": null,
    "requirement": null,
    "email": null,
    "phone": null,
    "intent": "INQUIRY"
}}
"""

    response = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            temperature=0.1
        )
    )

    return json.loads(response.text)
