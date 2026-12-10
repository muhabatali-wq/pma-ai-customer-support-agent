import streamlit as st

_CSS = """
<style>
    .block-container { padding-top: 2rem; max-width: 1200px; }

    div[data-testid="stMetric"] {
        background: #F4F6FA;
        border: 1px solid #E5E7EB;
        border-radius: 12px;
        padding: 14px 18px;
    }
    div[data-testid="stMetricLabel"] { color: #6B7280; font-size: 0.85rem; }
    div[data-testid="stMetricValue"] { color: #1F2937; font-weight: 700; }

    h1 { color: #4F46E5; font-weight: 800; letter-spacing: -0.5px; }
    h2 {
        color: #1F2937;
        font-weight: 700;
        border-left: 5px solid #4F46E5;
        padding-left: 12px;
        margin-top: 0.5rem;
    }
    h3 { color: #374151; font-weight: 600; }

    hr { margin: 1.8rem 0; }
    .stButton > button, .stFormSubmitButton > button {
        border-radius: 8px;
        font-weight: 600;
    }
</style>
"""


def apply_theme():
    st.markdown(_CSS, unsafe_allow_html=True)
