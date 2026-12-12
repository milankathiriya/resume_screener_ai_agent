# Automated Resume Screener — Groq AI + LangChain + Google Sheets

A ready-to-run Streamlit application based on the supplied workflow:

**PDF / email input → PDF text extraction → Groq AI score & parse → LangChain structured output + skill matching → Google Sheets candidate log → interview email draft**

## Free-to-use stack

- Python and Streamlit
- Groq API using its available free developer tier (subject to current quotas, rate limits, model availability and terms)
- LangChain + Pydantic structured parsing and validation retry
- Google Sheets API (no charge for standard API usage within current quotas)
- PyPDF for extracting selectable text from PDF resumes
- Local CSV backup

A Groq API key and Google Cloud service-account setup are required. The project itself has no paid dependency. Free tiers and quotas can change.

## 1. Requirements

- Python 3.10–3.12 recommended
- macOS, Windows or Linux
- Internet connection
- Groq API key
- Google account

## 2. Install the project

### macOS / Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
cp .env.example .env
```

### Windows PowerShell

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
copy .env.example .env
```

## 3. Configure Groq

1. Visit https://console.groq.com/
2. Create/sign in to an account and generate an API key.
3. Enter the key in the Streamlit sidebar when running the app, or set `GROQ_API_KEY` in `.env`.
4. The default model is `openai/gpt-oss-20b`. Model access can vary by account; choose a model enabled for your Groq account from the [supported models list](https://console.groq.com/docs/models).

Groq processes resume text on its service. Review current provider privacy and data-retention terms before sending personal information.

## 4. Configure Google Sheets (one-time)

1. Open https://console.cloud.google.com/
2. Create a Google Cloud project.
3. Enable **Google Sheets API**. If the project asks for it, also enable **Google Drive API**.
4. Go to **IAM & Admin → Service Accounts**.
5. Create a service account.
6. Open the service account → **Keys → Add key → Create new key → JSON**.
7. Download the JSON key and keep it private.
8. Create a Google Spreadsheet.
9. Open the downloaded JSON file and copy the `client_email` value.
10. Share your spreadsheet with that email address and grant **Editor** access.
11. Copy the spreadsheet ID from its URL. It is the long value between `/d/` and `/edit`.

Example URL:
`https://docs.google.com/spreadsheets/d/YOUR_SPREADSHEET_ID/edit`

The app's sidebar accepts the spreadsheet ID, worksheet name, and service-account JSON file. It creates the worksheet and column headers if needed.

### Sheet columns

The app automatically creates these columns in row 1:

`screened_at, candidate_name, email, phone, target_role, fit_score, recommendation, experience_years, matched_skills, missing_skills, skills, projects, education, summary, evidence, interview_questions, source_file, provider, model`

Use a new, empty worksheet named `Candidates` for the first run. Do not put other data in row 1.

## 5. Run the application

From the project folder:

```bash
streamlit run app.py
```

Open the local URL shown in the terminal, usually:

`http://localhost:8501`

## 6. Screen resumes

1. Enter the target role (example: Entry-Level BCA Developer).
2. Write the job description and required skills.
3. Upload one or more text-based PDF resumes.
4. Configure the scoring weights in the sidebar.
5. Enter the Groq API key, model and Google Sheet details.
6. Upload the service-account JSON in the sidebar.
7. Select **Append candidate records to Google Sheets**.
8. Optionally select local CSV backup.
9. Click **Screen resumes with Groq AI**.
10. Review fit score, recommendation, matched skills, missing skills, evidence and interview questions.
11. Review and copy the generated interview email draft.


## Project structure

```text
resume_screener_google_sheets/
├── app.py
├── email_intake.py
├── requirements.txt
├── .env.example
├── README.md
├── src/
│   ├── __init__.py
│   └── pipeline.py
├── uploads/
└── data/
```

## How the pipeline works

- **Trigger & input:** Streamlit PDF upload; optional IMAP attachment intake.
- **PDF parsing:** PyPDF extracts selectable text.
- **Groq AI:** LangChain sends role criteria and resume text to Groq.
- **Structured parsing:** PydanticOutputParser validates the response. Invalid output is returned to the model with the validation error for up to two corrections (three total attempts).
- **Filter & match:** the prompt supplies weighted criteria and requests matched skills, missing skills and supporting evidence.
- **Google Sheets:** gspread appends a candidate row using the service account.
- **Backup:** optionally appends the candidate record to local CSV.

## Important limitations and responsible use

- This is a **decision-support prototype**, not an automatic hiring authority. A human must review every result against the original resume.
- AI scores can be inaccurate or inconsistent. Never reject a candidate solely on an AI score.
- The prompt tells the model not to use protected/sensitive characteristics. This is a prompt-level safeguard, not a legal guarantee. Audit results for unfair bias.
- Do not score age, gender, caste, religion, disability, marital/family status, photos or other protected traits.
- Process only resumes you are authorized to use. Restrict spreadsheet sharing and local file access. Apply a retention and deletion policy.
- Scanned/image-only PDFs are not OCR'd; convert them to searchable PDFs before upload.

