# P&MA AI Customer Support Agent

An AI-powered customer support, lead management, and sales assistance system developed by **P&MA AI Systems** using Python, Streamlit, Google Gemini AI, and SQLite.

## Overview

P&MA AI Customer Support Agent helps businesses automate customer communication, classify customer inquiries, capture potential leads, manage follow-ups, and organize sales activities through an administrative dashboard.

## Features

### AI Customer Support
- Google Gemini-powered customer responses
- ORDER and INQUIRY classification
- Customer information extraction
- Conversation history management

### Lead Management
- Automatic lead extraction
- Customer search and status management
- Lead priority and scoring
- Customer contact information management
- CSV export

### Customer Analytics
- Real and test customer separation
- Manual conversation verification
- Real and test conversation analytics
- Unverified conversation tracking
- Test records excluded from business revenue analytics

### AI Sales Assistant
- Business performance analysis
- Lead and order statistics
- Lead priority analysis
- Revenue analysis with separate PKR and USD totals
- AI-generated sales recommendations

### AI Proposal Generator
- AI-assisted business proposals
- Editable proposal content
- PKR and USD pricing support
- Project timeline and pricing validation
- PDF proposal generation
- Saved proposal history

### Email Automation
- New order email notifications
- Customer follow-up emails
- Follow-up history
- Scheduled customer reminders

## Technology Stack

| Technology | Purpose |
|---|---|
| Python 3.11 | Application development |
| Streamlit | Customer interface and admin dashboard |
| Google Gemini API | AI responses and analysis |
| SQLite | Customer and conversation database |
| Pandas | Data processing and analytics |
| Python-dotenv | Environment configuration |
| ReportLab | PDF proposal generation |
| Gmail SMTP | Email notifications |

## Project Structure

```text
AI-Customer-Support-Agent/
│
├── app.py
├── admin.py
├── ai_agent.py
├── ai_proposal.py
├── sales_assistant.py
├── lead_scoring.py
├── proposal_generator.py
├── database.py
├── notifications.py
├── reminder_worker.py
├── update_lead_scores.py
├── verify_scoring.py
├── cleanup_test_lead.py
├── requirements.txt
├── .gitignore
├── README.md
│
├── data/
│   └── customer_support.db
│
└── generated_proposals/
```

Note: The database, environment files, and generated customer proposals are local application data and should not be uploaded to a public repository.

## Installation

### 1. Clone the repository

```bash
git clone https://github.com/muhabatali-wq/pma-ai-customer-support-agent.git
cd pma-ai-customer-support-agent
```

### 2. Create a virtual environment

```bash
python -m venv .venv
```

Activate on Windows PowerShell:

```powershell
.venv\Scripts\Activate.ps1
```

### 3. Install dependencies

```bash
python -m pip install -r requirements.txt
```

### 4. Configure environment variables

Create a `.env` file in the project root:

```env
GEMINI_API_KEY=your_gemini_api_key
GMAIL_SENDER=your_email@gmail.com
GMAIL_APP_PASSWORD=your_gmail_app_password
NOTIFICATION_EMAIL=your_notification_email@gmail.com
```

Use your own valid credentials. Never publish your API key, Gmail app password, or private customer information.

### 5. Start the customer application

```bash
streamlit run app.py
```

### 6. Start the admin dashboard

Open another PowerShell terminal in the project directory, activate the virtual environment, and run:

```bash
streamlit run admin.py
```

## Customer and Sales Workflow

1. A customer sends a message through the application.
2. Gemini generates a customer support response.
3. The system identifies ORDER or INQUIRY intent.
4. Customer information can be extracted and saved as a lead.
5. Lead scoring evaluates available customer information.
6. The admin dashboard displays leads and conversations.
7. Authorized staff can review and verify conversations.
8. The sales assistant analyzes eligible real customer records.
9. A proposal can be generated and exported as a PDF.
10. Follow-up emails and reminders support customer management.

## Lead Scoring

The lead scoring module evaluates available information such as:

- Customer intent
- Email and phone availability
- Business name
- Requirement details
- Relevant service keywords

The system assigns a numerical score and priority category. Scores are automated indicators, not guarantees that a lead will become a customer.

## Real and Test Data Separation

The dashboard supports separate real and test customer analytics.

- Test leads are excluded from business performance and revenue calculations.
- Conversations can be manually classified as real or test.
- Unverified conversations remain identifiable for review.
- Test records remain available for development and testing.

Always verify customer records before treating them as actual business opportunities or revenue.

## Email Reminders

The application supports scheduled reminders through Windows Task Scheduler in the local Windows setup.

For a new installation, configure the scheduled task separately. The computer must be running and available when the task is scheduled.

Cloud deployment requires a separate scheduled-job configuration.

## Security

- API credentials are stored in environment variables.
- `.env` files are excluded from Git.
- Local SQLite databases are excluded from Git.
- Generated proposal PDFs are excluded from Git.
- Backup files are excluded from Git.
- Customer information should never be published without authorization.

## Limitations and Responsible Use

- Gemini responses depend on API availability and model output.
- Internet access is required for cloud AI and email services.
- Email delivery depends on valid SMTP configuration.
- Lead scores and AI recommendations require human review.
- Proposal content and commercial terms should be reviewed and approved before sending.
- Local scheduled reminders require the computer to be available.

## Developer

**P&MA AI Systems**

AI Automation | AI Agents | AI Software Solutions

GitHub: https://github.com/muhabatali-wq

---

Built with Python, Streamlit, Google Gemini AI, and SQLite.
