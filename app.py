import json
import os
from pathlib import Path

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

from src.pipeline import (
    extract_pdf_text, screen_resume_with_groq, append_to_google_sheet,
    append_to_local_csv, build_interview_email, normalize_weights
)

load_dotenv()
ROOT = Path(__file__).parent
UPLOAD_DIR = ROOT / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)

st.set_page_config(page_title="AI Resume Screener | Google Sheets", page_icon="📄", layout="wide")
st.title("📄 Automated Resume Screener")
st.caption("Groq AI + LangChain + Google Sheets | PDF → AI screening → candidate log → interview email draft")

with st.sidebar:
    st.header("⚙️ Configuration")
    groq_key = st.text_input("Groq API key", value=os.getenv("GROQ_API_KEY", ""), type="password")
    model = st.text_input("Groq model", value=os.getenv("GROQ_MODEL", "openai/gpt-oss-20b"))
    st.caption("Get an API key from https://console.groq.com/")

    st.divider()
    st.subheader("Scoring weights")
    skills_w = st.slider("Required skills", 0, 100, 50)
    projects_w = st.slider("Projects / practical evidence", 0, 100, 25)
    education_w = st.slider("Education", 0, 100, 15)
    experience_w = st.slider("Relevant experience", 0, 100, 10)
    weights = normalize_weights({
        "skills": skills_w, "projects": projects_w,
        "education": education_w, "experience": experience_w
    })

    st.divider()
    st.subheader("Google Sheets")
    sheet_id = st.text_input("Google Spreadsheet ID", value=os.getenv("GOOGLE_SHEET_ID", ""))
    worksheet_name = st.text_input("Worksheet name", value=os.getenv("GOOGLE_WORKSHEET", "Candidates"))
    service_account_file = st.file_uploader(
        "Upload Google service-account JSON", type=["json"],
        help="The JSON key is used only by this app session. Do not share it."
    )
    st.caption("Share your Google Sheet with the service-account email as Editor.")

tab_screen, tab_records, tab_setup = st.tabs(["🚀 Screen resumes", "📊 Session results", "📘 Setup guide"])

with tab_screen:
    left, right = st.columns([1, 1])
    with left:
        st.subheader("1. Target job criteria")
        role = st.text_input("Target role", value="Entry-Level BCA Developer")
        job_description = st.text_area(
            "Job description and required criteria",
            value="""Role: Entry-Level BCA Developer
Required skills: Python fundamentals, OOP, SQL, basic data analysis, Git.
Preferred skills: Pandas, NumPy, Power BI, Flask or Streamlit.
Evidence: academic/personal projects, internships and practical work.
Evaluate only job-related evidence. Do not infer or score protected or sensitive traits.""",
            height=260
        )
    with right:
        st.subheader("2. Resume input")
        uploaded = st.file_uploader("Upload PDF resumes", type=["pdf"], accept_multiple_files=True)
        st.caption("You can also place PDF files in the project's uploads/ folder.")
        folder_pdfs = sorted(UPLOAD_DIR.glob("*.pdf"))
        include_folder = st.checkbox(f"Include PDFs from uploads folder ({len(folder_pdfs)} found)")

    st.subheader("3. Output options")
    save_google = st.checkbox("Append candidate records to Google Sheets", value=True)
    save_csv = st.checkbox("Also save a local CSV backup", value=True)
    if save_google and (not sheet_id or service_account_file is None):
        st.info("To enable Google Sheets logging, enter the spreadsheet ID and upload the service-account JSON in the sidebar.")

    if st.button("🔍 Screen resumes with Groq AI", type="primary", use_container_width=True):
        if not groq_key:
            st.error("Enter your Groq API key in the sidebar.")
        elif not job_description.strip():
            st.error("Enter the target job criteria.")
        elif not uploaded and not (include_folder and folder_pdfs):
            st.warning("Upload at least one PDF resume or select PDFs from uploads/.")
        else:
            files_to_process = [(f.name, f.getvalue()) for f in (uploaded or [])]
            if include_folder:
                files_to_process.extend((p.name, p.read_bytes()) for p in folder_pdfs)
            sa_info = None
            if save_google and sheet_id and service_account_file:
                try:
                    sa_info = json.loads(service_account_file.getvalue().decode("utf-8"))
                except Exception as e:
                    st.error(f"Invalid service-account JSON: {e}")
                    st.stop()

            progress = st.progress(0)
            for idx, (filename, pdf_bytes) in enumerate(files_to_process):
                st.markdown(f"### {idx+1}. {filename}")
                try:
                    resume_text = extract_pdf_text(pdf_bytes)
                    if len(resume_text.strip()) < 40:
                        raise ValueError("No readable text found. This may be a scanned PDF; OCR it before uploading.")
                    result = screen_resume_with_groq(
                        resume_text=resume_text, role=role,
                        job_description=job_description, api_key=groq_key,
                        model=model, weights=weights
                    )
                    result["source_file"] = filename
                    result["target_role"] = role

                    saved_to = []
                    if save_google:
                        if sa_info and sheet_id:
                            append_to_google_sheet(result, sa_info, sheet_id, worksheet_name)
                            saved_to.append("Google Sheets")
                        else:
                            st.warning("Google Sheets not configured; this candidate was not sent to a spreadsheet.")
                    if save_csv:
                        append_to_local_csv(result, ROOT / "data" / "candidates.csv")
                        saved_to.append("local CSV")

                    c1, c2, c3 = st.columns(3)
                    c1.metric("Fit score", f"{result['fit_score']}/100")
                    c2.metric("Recommendation", result["recommendation"])
                    c3.metric("Experience", f"{result['experience_years']} years")
                    st.write("**Candidate:**", result.get("candidate_name") or "Not found")
                    st.write("**Email:**", result.get("email") or "Not found")
                    st.write("**Summary:**", result["summary"])
                    st.write("**Matched skills:**", ", ".join(result["matched_skills"]) or "None identified")
                    st.write("**Skill gaps:**", ", ".join(result["missing_skills"]) or "None identified")
                    st.write("**Evidence:**")
                    for evidence in result["evidence"]:
                        st.write(f"- {evidence}")
                    st.write("**Suggested interview questions:**")
                    for question in result["interview_questions"]:
                        st.write(f"- {question}")
                    st.caption("Saved to: " + (", ".join(saved_to) if saved_to else "No destination"))
                    st.text_area(
                        "Interview email draft — review and copy before sending",
                        build_interview_email(result, role),
                        height=190, key=f"email_{idx}"
                    )
                except Exception as e:
                    st.error(f"Could not process {filename}: {e}")
                progress.progress((idx + 1) / len(files_to_process))
            st.success("Screening run completed.")

with tab_records:
    st.subheader("Local session history")
    csv_path = ROOT / "data" / "candidates.csv"
    if csv_path.exists():
        df = pd.read_csv(csv_path)
        st.dataframe(df, use_container_width=True, hide_index=True)
        st.download_button("⬇️ Download CSV", df.to_csv(index=False).encode("utf-8"),
                           "candidates.csv", "text/csv")
        try:
            excel_buffer = __import__("io").BytesIO()
            df.to_excel(excel_buffer, index=False, engine="openpyxl")
            st.download_button("⬇️ Download Excel", excel_buffer.getvalue(),
                               "candidates.xlsx",
                               "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        except Exception:
            st.caption("Excel export unavailable; CSV export is still available.")
    else:
        st.info("No local candidate records yet. Google Sheets records appear in your spreadsheet.")

with tab_setup:
    st.subheader("Google Sheets setup")
    st.markdown("""
1. Open [Google Cloud Console](https://console.cloud.google.com/), create a project and enable **Google Sheets API**.
2. Create a **Service Account** and generate a JSON key.
3. Create a Google Spreadsheet.
4. Open the service-account JSON and copy its `client_email`.
5. Share your spreadsheet with that email address and give it **Editor** access.
6. Copy the spreadsheet ID from its URL. It is the value between `/d/` and `/edit`.
7. Enter the spreadsheet ID, worksheet name and upload the JSON key in the sidebar.
8. Enable **Append candidate records to Google Sheets** and run screening.

The app creates the worksheet and column headings if they do not exist.
""")
    st.subheader("Workflow")
    st.markdown("""
**PDF/Form/Email → PyPDF text extraction → Groq AI structured parsing → LangChain skill matching → Google Sheets row + local CSV backup → interview email draft**

The email trigger is an optional helper script (`email_intake.py`) that fetches unseen PDF attachments over IMAP into `uploads/`. It does not send invitations automatically.
""")
    st.warning("""
Responsible use: this is a decision-support prototype. Review every score against the original resume.
Do not score or infer protected traits such as age, gender, caste, religion, disability or marital status.
Obtain authorization to process resumes, restrict spreadsheet access and follow a retention/deletion policy.
Groq receives resume text for processing; review its current privacy and retention terms.
""")
