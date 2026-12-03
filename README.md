# 🤖 P&MA AI Customer Support Agent



An AI-powered customer support and lead management system developed by **P&MA AI Systems**, using Python, Streamlit, Gemini AI, and SQLite.



# 🚀 Overview



P&MA AI Customer Support Agent helps businesses manage customer conversations, identify potential orders and inquiries, capture leads, send email notifications, and organize customer follow-ups.



# ✨ Features



\- AI-powered customer support using Google Gemini

\- Automatic ORDER and INQUIRY classification

\- Customer information and lead extraction

\- SQLite database for customer records and conversations

\- Admin dashboard for lead management

\- Customer search and lead status tracking

\- CSV export

\- Automatic email notifications for new orders

\- Customer follow-up email system

\- Scheduled follow-up reminders

\- Customer conversation history



# 🛠️ Technology Stack



\- Python 3.11

\- Streamlit

\- Google Gemini API

\- SQLite

\- Pandas

\- Python-dotenv

\- Gmail SMTP



# 📁 Project Structure



```text

AI-Customer-Support-Agent/

│

├── app.py

├── admin.py

├── ai\_agent.py

├── database.py

├── notifications.py

├── reminder\_worker.py

├── requirements.txt

├── .gitignore

├── .env                 # Keep private; do not upload

└── data/

&#x20;   └── customer\_support.db

```



# ⚙️ Installation



# 1. Clone the repository



```bash

git clone https://github.com/muhabatali-wq/pma-ai-customer-support-agent.git

cd pma-ai-customer-support-agent

```



# 2. Create a virtual environment



```bash

python -m venv .venv

```



Activate it on Windows:



```powershell

.venv\\Scripts\\Activate.ps1

```



# 3. Install dependencies



```bash

pip install -r requirements.txt

```



# 4. Configure environment variables



Create a `.env` file in the project root:



```env

GEMINI\_API\_KEY=your\_gemini\_api\_key

GMAIL\_SENDER=your\_email@gmail.com

GMAIL\_APP\_PASSWORD=your\_gmail\_app\_password

NOTIFICATION\_EMAIL=your\_notification\_email@gmail.com

```



Never upload your `.env` file or share your API keys and email app password.



# 5. Run the customer support application



```bash

streamlit run app.py

```



# 6. Run the admin dashboard



Open another terminal in the project directory:



```bash

streamlit run admin.py

```



# 📧 Email Automation



The application supports:

\- New order email notifications

\- Customer follow-up emails

\- Scheduled lead reminders



Reminder automation uses Windows Task Scheduler in the local setup. Cloud deployment requires a separate scheduled-job configuration.



# 🔐 Security



\- API keys and email credentials are stored in environment variables.

\- `.env` and local database files are excluded from Git.

\- Never commit private credentials or customer information.



# 🎯 Project Goal



To help businesses improve customer communication, automate repetitive support tasks, and manage potential customers more efficiently.



# 👨‍💻 Developer



**P&MA AI Systems**



AI Automation | AI Agents | AI Software Solutions



GitHub: https://github.com/muhabatali-wq



\---



*Built with Python and Google Gemini AI.*


