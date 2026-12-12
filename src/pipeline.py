import csv
import json
import os
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from typing import List, Literal, Optional

import pandas as pd
from pydantic import BaseModel, Field, ValidationError
from pypdf import PdfReader
from langchain_groq import ChatGroq
from langchain_core.messages import SystemMessage, HumanMessage
from langchain_core.output_parsers import PydanticOutputParser


class ResumeAssessment(BaseModel):
    candidate_name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    summary: str
    skills: List[str] = Field(default_factory=list)
    projects: List[str] = Field(default_factory=list)
    experience_years: float = 0.0
    education: List[str] = Field(default_factory=list)
    fit_score: int = Field(ge=0, le=100)
    matched_skills: List[str] = Field(default_factory=list)
    missing_skills: List[str] = Field(default_factory=list)
    evidence: List[str] = Field(default_factory=list)
    recommendation: Literal["Strong match", "Potential match", "Low match", "Needs human review"]
    interview_questions: List[str] = Field(default_factory=list)


COLUMNS = [
    "screened_at", "candidate_name", "email", "phone", "target_role",
    "fit_score", "recommendation", "experience_years", "matched_skills",
    "missing_skills", "skills", "projects", "education", "summary",
    "evidence", "interview_questions", "source_file", "provider", "model"
]


def normalize_weights(weights: dict) -> dict:
    total = sum(weights.values())
    if total <= 0:
        return {"skills": 100, "projects": 0, "education": 0, "experience": 0}
    return {key: round(value / total * 100, 2) for key, value in weights.items()}


def extract_pdf_text(pdf_bytes: bytes) -> str:
    reader = PdfReader(BytesIO(pdf_bytes))
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def _json_from_response(content) -> str:
    raw = content if isinstance(content, str) else str(content)
    raw = raw.strip()
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
    return raw


def screen_resume_with_groq(resume_text: str, role: str, job_description: str,
                            api_key: str, model: str, weights: dict) -> dict:
    if not api_key:
        raise ValueError("Groq API key is required.")
    llm = ChatGroq(model=model, groq_api_key=api_key, temperature=0)
    parser = PydanticOutputParser(pydantic_object=ResumeAssessment)
    weight_text = json.dumps(normalize_weights(weights))
    system = f"""You are an evidence-based resume screening assistant.
Assess only job-related qualifications. Never infer or score age, gender, caste,
religion, disability, marital/family status, photograph, or other protected traits.
Do not invent details. Use null, empty lists or 0 when evidence is absent.
Use this normalized rubric (percentage weights): {weight_text}.
Score 0-100. 80-100 Strong match; 60-79 Potential match; 0-59 Low match.
If text is inadequate or ambiguous, choose Needs human review.
Include brief evidence from the resume for key judgments.
Return data following the exact format instructions.
"""
    prompt = f"""Target role: {role}

Job description and criteria:
{job_description[:12000]}

Resume text:
{resume_text[:22000]}

{parser.get_format_instructions()}
"""
    messages = [SystemMessage(content=system), HumanMessage(content=prompt)]
    last_error = None
    for attempt in range(3):
        response = llm.invoke(messages)
        raw = _json_from_response(response.content)
        try:
            assessment = parser.parse(raw)
            data = assessment.model_dump()
            data.update({
                "screened_at": datetime.now(timezone.utc).isoformat(),
                "provider": "Groq",
                "model": model
            })
            return data
        except Exception as exc:
            last_error = str(exc)
            messages.append(HumanMessage(content=(
                "The previous output failed validation. Fix it and return the complete "
                "corrected object only. Validation error:\n" + last_error +
                "\nPrevious output:\n" + raw[:10000]
            )))
    raise ValueError(f"Could not validate Groq response after 3 attempts: {last_error}")


def _cell_value(value):
    if isinstance(value, (list, dict)):
        return json.dumps(value, ensure_ascii=False)
    if value is None:
        return ""
    return value


def _row(result: dict) -> list:
    return [_cell_value(result.get(col, "")) for col in COLUMNS]


def append_to_google_sheet(result: dict, service_account_info: dict,
                           spreadsheet_id: str, worksheet_name: str = "Candidates"):
    import gspread
    from google.oauth2.service_account import Credentials

    scopes = [
        "https://www.googleapis.com/auth/spreadsheets",
        "https://www.googleapis.com/auth/drive"
    ]
    credentials = Credentials.from_service_account_info(service_account_info, scopes=scopes)
    client = gspread.authorize(credentials)
    spreadsheet = client.open_by_key(spreadsheet_id)
    try:
        worksheet = spreadsheet.worksheet(worksheet_name)
    except gspread.WorksheetNotFound:
        worksheet = spreadsheet.add_worksheet(title=worksheet_name, rows=1000, cols=len(COLUMNS))
    existing = worksheet.row_values(1)
    if not existing:
        worksheet.append_row(COLUMNS, value_input_option="USER_ENTERED")
    elif existing[:len(COLUMNS)] != COLUMNS:
        raise ValueError(
            "The first row of the selected worksheet does not match this app's headers. "
            "Use a new empty worksheet or make its first row match the README column list."
        )
    worksheet.append_row(_row(result), value_input_option="USER_ENTERED")


def append_to_local_csv(result: dict, csv_path: Path):
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    exists = csv_path.exists()
    with csv_path.open("a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        if not exists:
            writer.writeheader()
        writer.writerow({key: _cell_value(result.get(key, "")) for key in COLUMNS})


def build_interview_email(result: dict, role: str) -> str:
    name = result.get("candidate_name") or "Candidate"
    return f"""Subject: Interview Invitation – {role}

Hello {name},

Thank you for sharing your resume and your interest in the {role} opportunity.

We would like to invite you for the next stage of the selection process. Please reply with your availability for an interview.

We will share the meeting details after confirming a suitable time.

Regards,
Recruitment Team
"""
