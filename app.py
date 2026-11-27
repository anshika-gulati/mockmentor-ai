import json
import html
import hashlib
import hmac
import os
import re
import secrets
import sqlite3
from datetime import datetime
from pathlib import Path

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

VOICE_ANSWER_COMPONENT = st.components.v2.component(
    "mockmentor_voice_answer",
    html="""
    <div class="voice-answer-control">
      <button class="voice-answer-button" type="button">🎙 Speak your answer</button>
      <div class="voice-answer-status" aria-live="polite">Allow microphone access, then speak.</div>
      <div class="voice-answer-preview">Your spoken words will appear here.</div>
    </div>
    """,
    css="""
    .voice-answer-control {font-family:var(--st-font);color:var(--st-text-color);}
    .voice-answer-button {background:#17624e;color:white;border:0;border-radius:9px;padding:10px 16px;font-size:15px;cursor:pointer;}
    .voice-answer-button:disabled {opacity:.7;cursor:wait;}
    .voice-answer-status {font-size:13px;color:#68756f;margin-top:8px;}
    .voice-answer-preview {font-size:14px;color:#263933;background:#f1f5f2;border-radius:8px;padding:10px 12px;margin-top:8px;min-height:22px;white-space:pre-wrap;}
    """,
    js="""
    export default function(component) {
      const { parentElement, data, setStateValue } = component;
      const button = parentElement.querySelector('.voice-answer-button');
      const status = parentElement.querySelector('.voice-answer-status');
      const preview = parentElement.querySelector('.voice-answer-preview');
      const initial = (data?.initial || '').trim();
      let recognition = null;
      let listening = false;
      let additions = '';
      let interim = '';

      const showWords = () => {
        const allWords = [initial, additions.trim(), interim.trim()].filter(Boolean).join(' ');
        preview.textContent = allWords || 'Your spoken words will appear here.';
      };

      button.addEventListener('click', () => {
        const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
        if (!SpeechRecognition) {
          status.textContent = 'Speech input is unavailable in this browser. Try Chrome or Edge.';
          return;
        }
        if (listening) {
          button.disabled = true;
          status.textContent = 'Finishing your answer…';
          recognition.stop();
          return;
        }

        additions = '';
        interim = '';
        recognition = new SpeechRecognition();
        recognition.lang = 'en-IN';
        recognition.continuous = true;
        recognition.interimResults = true;
        recognition.onstart = () => {
          listening = true;
          button.textContent = '⏹ Stop speaking';
          status.textContent = 'Listening… speak your answer.';
        };
        recognition.onresult = (event) => {
          interim = '';
          for (let i = event.resultIndex; i < event.results.length; i++) {
            const words = event.results[i][0].transcript.trim();
            if (event.results[i].isFinal && words) additions += (additions ? ' ' : '') + words;
            else interim += (interim ? ' ' : '') + words;
          }
          showWords();
        };
        recognition.onerror = (event) => {
          status.textContent = event.error === 'not-allowed'
            ? 'Microphone access is blocked. Allow it in your browser settings and try again.'
            : 'Speech could not be captured. Check your microphone and try again.';
        };
        recognition.onend = () => {
          listening = false;
          button.disabled = false;
          button.textContent = '🎙 Speak your answer';
          interim = '';
          const transcript = [initial, additions.trim()].filter(Boolean).join(' ').trim();
          if (transcript && transcript !== initial) {
            setStateValue('transcript', transcript);
            status.textContent = 'Transcript added to your answer box. Review it before continuing.';
          } else if (!status.textContent.startsWith('Microphone access is blocked')) {
            status.textContent = 'No speech was captured. Try speaking a little closer to the microphone.';
          }
          showWords();
        };
        try {
          recognition.start();
        } catch (error) {
          listening = false;
          button.disabled = false;
          status.textContent = 'Could not start speech input. Try again.';
        }
      });

      showWords();
      return () => { if (recognition && listening) recognition.abort(); };
    }
    """,
)

APP_DIR = Path(__file__).parent
DB_PATH = APP_DIR / "mockmentor.db"
st.set_page_config(page_title="MockMentor AI", page_icon="🎙️", layout="wide", initial_sidebar_state="collapsed")

st.markdown("""
<style>
[data-testid="stSidebar"], [data-testid="collapsedControl"], #MainMenu, footer {display:none !important;}
.stApp {background:#f7f8f6;color:#172c27}
[data-testid="stHeader"] {background:transparent}
.block-container {max-width:1120px;padding-top:2rem;padding-bottom:3rem}
.hero {min-height:65vh;display:flex;flex-direction:column;justify-content:center;align-items:center;text-align:center;padding:3rem 1rem}
.hero h1 {font-size:clamp(2rem,5vw,4.5rem);white-space:nowrap;letter-spacing:-.06em;color:#164f40;margin:0 0 .7rem}
.hero p {font-size:1.15rem;color:#68756f;max-width:620px;margin:0 auto 2rem}
.auth-hero {min-height:48vh;padding:1rem 1rem .5rem}
.auth-hero h1 {font-size:clamp(2rem,4vw,3.5rem)}
.auth-hero p {margin-bottom:.5rem}
.eyebrow {font-size:.76rem;font-weight:700;letter-spacing:.18em;text-transform:uppercase;color:#688f7f;margin-bottom:1rem}
.brand {font-weight:750;color:#164f40;letter-spacing:-.03em}
.question-card {background:#fff;border:1px solid #e5ebe7;border-radius:18px;padding:1.6rem 1.8rem;font-size:1.3rem;line-height:1.55;color:#263933}
.metric-card {background:white;border:1px solid #e5ebe7;padding:1.2rem;border-radius:14px}
div.stButton > button[kind="primary"] {background:#17624e;border:0;border-radius:10px;min-height:3rem;font-weight:650}
div.stButton > button {border-radius:10px}
.muted {color:#75817c}
</style>
""", unsafe_allow_html=True)

ROLES = ["Software Engineer", "Data Analyst", "Data Scientist", "Product Manager", "Business Analyst", "Marketing Associate", "HR Associate", "Other / Custom"]
FOCUSES = ["Technical", "Behavioral", "HR", "Mixed"]
LEVELS = ["Beginner", "Intermediate", "Advanced"]
QUESTION_BANK = {
    "Technical": [
        "Tell me about a technical project you worked on and the decisions you made.",
        "How would you investigate a service that has suddenly become slow?",
        "Describe a challenging technical problem and how you solved it.",
        "How do you make sure your code or analysis is reliable?",
        "What trade-offs do you consider when choosing a solution?",
    ],
    "Behavioral": [
        "Tell me about a time you had to work through a difficult challenge.",
        "Describe a time you received feedback and what you did with it.",
        "Tell me about a time you worked with someone whose approach differed from yours.",
        "Give an example of how you handled competing priorities.",
        "What achievement are you proud of, and what was your contribution?",
    ],
    "HR": [
        "Could you introduce yourself and explain what you are looking for in your next role?",
        "What interests you about this role?",
        "What is one strength you would bring to a team?",
        "What is a skill you are currently working to improve?",
        "What kind of environment helps you do your best work?",
    ],
    "Mixed": [
        "Could you introduce yourself and highlight an experience relevant to this role?",
        "Tell me about a challenge you solved and the steps you took.",
        "How do you collaborate when a project has a tight deadline?",
        "Describe a decision you made using evidence or data.",
        "What would you like to learn or accomplish in this role?",
    ],
}

class PostgresConnection:
    """Small adapter that lets the app use the same parameterized SQL on Postgres."""
    def __init__(self, connection):
        self.connection = connection

    def execute(self, statement, parameters=()):
        return self.connection.execute(statement.replace("?", "%s"), parameters)

    def commit(self):
        self.connection.commit()

    def close(self):
        self.connection.close()

def db():
    try:
        database_url = st.secrets.get("DATABASE_URL", "")
    except Exception:
        database_url = ""
    database_url = database_url or os.environ.get("DATABASE_URL", "")
    if database_url:
        import psycopg
        con = PostgresConnection(psycopg.connect(database_url, sslmode="require", connect_timeout=10))
        con.execute("CREATE TABLE IF NOT EXISTS users (username TEXT PRIMARY KEY, display_name TEXT NOT NULL, password_salt TEXT NOT NULL, password_hash TEXT NOT NULL, created_at TEXT NOT NULL)")
        con.execute("CREATE TABLE IF NOT EXISTS interviews (id BIGSERIAL PRIMARY KEY, created_at TEXT, role TEXT, focus TEXT, difficulty TEXT, score DOUBLE PRECISION, strengths TEXT, improvements TEXT, answers TEXT, user_id TEXT, feedback_mode TEXT)")
        con.execute("ALTER TABLE interviews ADD COLUMN IF NOT EXISTS user_id TEXT")
        con.execute("ALTER TABLE interviews ADD COLUMN IF NOT EXISTS questions TEXT")
        con.execute("ALTER TABLE interviews ADD COLUMN IF NOT EXISTS feedback_mode TEXT")
    else:
        con = sqlite3.connect(DB_PATH)
        con.execute("CREATE TABLE IF NOT EXISTS users (username TEXT PRIMARY KEY, display_name TEXT NOT NULL, password_salt TEXT NOT NULL, password_hash TEXT NOT NULL, created_at TEXT NOT NULL)")
        con.execute("CREATE TABLE IF NOT EXISTS interviews (id INTEGER PRIMARY KEY, created_at TEXT, role TEXT, focus TEXT, difficulty TEXT, score REAL, strengths TEXT, improvements TEXT, answers TEXT, user_id TEXT, questions TEXT, feedback_mode TEXT)")
        columns = {row[1] for row in con.execute("PRAGMA table_info(interviews)")}
        if "user_id" not in columns:
            con.execute("ALTER TABLE interviews ADD COLUMN user_id TEXT")
        if "questions" not in columns:
            con.execute("ALTER TABLE interviews ADD COLUMN questions TEXT")
        if "feedback_mode" not in columns:
            con.execute("ALTER TABLE interviews ADD COLUMN feedback_mode TEXT")
    # Existing project history belongs to Anshika; new accounts start with an empty history.
    con.execute("UPDATE interviews SET user_id='anshika' WHERE user_id IS NULL OR user_id=''")
    anshika = con.execute("SELECT username FROM users WHERE lower(display_name)='anshika' ORDER BY CASE WHEN username='anshika' THEN 0 ELSE 1 END LIMIT 1").fetchone()
    if anshika:
        con.execute("UPDATE interviews SET user_id=? WHERE user_id='anshika' AND ?<>'anshika'", (anshika[0], anshika[0]))
    con.commit()
    return con

def password_digest(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), 260_000).hex()

def authenticate():
    st.markdown('<section class="hero auth-hero"><h1>MockMentor AI</h1><p>Sign in to continue your interview practice.</p></section>', unsafe_allow_html=True)
    _, center, _ = st.columns([1, 1.2, 1])
    with center:
        mode = st.radio("Account", ["Sign in", "Create account"], horizontal=True, label_visibility="collapsed")
        with st.form("account_form"):
            username = st.text_input("Username", placeholder="Enter your username").strip().casefold()
            display_name = ""
            if mode == "Create account":
                display_name = st.text_input("Name", placeholder="Enter your name").strip()
            password = st.text_input("Password", type="password", placeholder="At least 8 characters")
            if mode == "Create account":
                confirm = st.text_input("Confirm password", type="password")
                submitted = st.form_submit_button("Create my private account", type="primary", use_container_width=True)
            else:
                confirm = ""
                submitted = st.form_submit_button("Sign in", type="primary", use_container_width=True)
        if submitted:
            if not username or not password:
                st.error("Enter your username and password.")
                return
            con = db()
            account = con.execute("SELECT username,display_name,password_salt,password_hash FROM users WHERE username=?", (username,)).fetchone()
            if mode == "Create account":
                if not display_name:
                    st.error("Enter the name you want shown in the app.")
                elif len(password) < 8:
                    st.error("Choose a password with at least 8 characters.")
                elif password != confirm:
                    st.error("The passwords do not match.")
                elif account:
                    st.error("That username is already in use. Please sign in instead.")
                else:
                    salt = secrets.token_bytes(16).hex()
                    con.execute("INSERT INTO users(username,display_name,password_salt,password_hash,created_at) VALUES(?,?,?,?,?)", (username, display_name, salt, password_digest(password, salt), datetime.now().isoformat(timespec="seconds")))
                    con.commit()
                    st.session_state.user = {"username": username, "display_name": display_name}
                    st.session_state.page = "home"
                    st.rerun()
            elif account and hmac.compare_digest(password_digest(password, account[2]), account[3]):
                st.session_state.user = {"username": account[0], "display_name": account[1]}
                st.session_state.page = "home"
                st.rerun()
            else:
                st.error("Username or password is incorrect.")
            con.close()

def set_page(page):
    st.session_state.page = page

def extract_resume_text(uploaded):
    if not uploaded:
        return ""
    raw = uploaded.getvalue()
    suffix = Path(uploaded.name).suffix.lower()
    try:
        if suffix == ".txt":
            return raw.decode("utf-8", errors="ignore")[:12000]
        if suffix == ".pdf":
            from pypdf import PdfReader
            import io
            reader = PdfReader(io.BytesIO(raw))
            return "\n".join(page.extract_text() or "" for page in reader.pages[:8])[:12000]
        if suffix == ".docx":
            from docx import Document
            import io
            doc = Document(io.BytesIO(raw))
            return "\n".join(p.text for p in doc.paragraphs)[:12000]
    except Exception:
        return ""
    return ""

def score_answer(answer, question, resume=""):
    words = re.findall(r"\b[\w'-]+\b", answer)
    lower = answer.lower()
    signals = ["because", "result", "learn", "example", "team", "impact", "improved", "measured", "first", "then", "finally"]
    signal_count = sum(1 for term in signals if term in lower)
    length = min(len(words) / 110, 1)
    structure = min(signal_count / 4, 1)
    specificity = min(len(set(w.lower() for w in words if len(w) > 5)) / 18, 1)
    relevance = min(0.35 + specificity * .5 + (0.15 if any(w in lower for w in question.lower().split() if len(w) > 5) else 0), 1)
    overall = round((length * .30 + structure * .25 + specificity * .20 + relevance * .25) * 10, 1)
    strengths, improvements = [], []
    if len(words) >= 55: strengths.append("You gave enough detail to make your answer easy to follow.")
    if signal_count >= 2: strengths.append("You included useful explanation, actions, or outcomes.")
    if not strengths: strengths.append("You addressed the question and have a clear starting point to build on.")
    if len(words) < 55: improvements.append("Add a specific example and explain the actions you personally took.")
    if "result" not in lower and "impact" not in lower and "improv" not in lower: improvements.append("End with the result, impact, or lesson from your example.")
    if signal_count < 2: improvements.append("Organize the answer as situation, action, and result for a clearer story.")
    return {"score": overall, "relevance": round(relevance*10,1), "communication": round((.4+structure*.6)*10,1), "completeness": round((.25+length*.75)*10,1), "strengths": strengths, "improvements": improvements or ["Add one measurable detail to make an already strong answer more memorable."]}

def gemini_api_key():
    """Read the Gemini key from Streamlit secrets or a local environment variable."""
    try:
        key = st.secrets.get("GEMINI_API_KEY", "")
    except Exception:
        key = ""
    return key or os.environ.get("GEMINI_API_KEY", "")

def gemini_json(prompt, schema):
    """Call Gemini without storing the interaction remotely and return its JSON result."""
    from google import genai

    client = genai.Client(api_key=gemini_api_key())
    try:
        model = st.secrets.get("GEMINI_MODEL", "gemini-3.8-flash")
    except Exception:
        model = "gemini-3.8-flash"
    response = client.interactions.create(
        model=model,
        input=prompt,
        store=False,
        response_format=[{"type": "text", "mime_type": "application/json", "schema": schema}],
    )
    return json.loads(response.output_text)

def generate_ai_questions(role, focus, difficulty, resume_text=""):
    schema = {
        "type": "object",
        "properties": {"questions": {"type": "array", "items": {"type": "string"}}},
        "required": ["questions"],
    }
    resume_context = re.sub(r"\s+", " ", resume_text).strip()[:5000] if resume_text else "No resume provided."
    prompt = (
        "Create exactly five clear, realistic mock interview questions. "
        "Return only the requested JSON. Questions must fit the role, focus, and difficulty. "
        "Do not ask for a company name or job description. Avoid duplicates and do not include answers.\n"
        f"Role: {role}\nFocus: {focus}\nDifficulty: {difficulty}\nResume context: {resume_context}"
    )
    data = gemini_json(prompt, schema)
    questions = [str(q).strip() for q in data.get("questions", []) if str(q).strip()]
    if len(questions) != 5:
        raise ValueError("Gemini did not return exactly five questions.")
    return questions

def evaluate_interview_with_ai(answers, questions, role, focus, difficulty):
    result_schema = {
        "type": "object",
        "properties": {
            "score": {"type": "number"},
            "relevance": {"type": "number"},
            "communication": {"type": "number"},
            "completeness": {"type": "number"},
            "strengths": {"type": "array", "items": {"type": "string"}},
            "improvements": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["score", "relevance", "communication", "completeness", "strengths", "improvements"],
    }
    schema = {
        "type": "object",
        "properties": {
            "results": {"type": "array", "items": result_schema},
            "strengths": {"type": "array", "items": {"type": "string"}},
            "improvements": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["results", "strengths", "improvements"],
    }
    qa_pairs = "\n\n".join(f"Question {i}: {q}\nAnswer {i}: {a}" for i, (q, a) in enumerate(zip(questions, answers), 1))
    prompt = (
        "You are a constructive interview coach. Evaluate each answer fairly and specifically. "
        "Score each dimension from 0 to 10: relevance to the question, communication/structure, "
        "and completeness/specific evidence. The per-answer score should be their balanced overall score. "
        "Give concise, supportive strengths and actionable improvements. Do not reward length alone. "
        "Do not invent facts about the candidate. Return one result per question in the same order, "
        "plus up to three overall strengths and improvements.\n"
        f"Role: {role}\nFocus: {focus}\nDifficulty: {difficulty}\n{qa_pairs}"
    )
    data = gemini_json(prompt, schema)
    raw_results = data.get("results", [])
    if len(raw_results) != len(questions):
        raise ValueError("Gemini returned an unexpected number of answer reviews.")
    results = []
    for item in raw_results:
        results.append({
            "score": round(max(0, min(10, float(item["score"]))), 1),
            "relevance": round(max(0, min(10, float(item["relevance"]))), 1),
            "communication": round(max(0, min(10, float(item["communication"]))), 1),
            "completeness": round(max(0, min(10, float(item["completeness"]))), 1),
            "strengths": [str(x).strip() for x in item.get("strengths", []) if str(x).strip()][:3],
            "improvements": [str(x).strip() for x in item.get("improvements", []) if str(x).strip()][:3],
        })
    overall_strengths = [str(x).strip() for x in data.get("strengths", []) if str(x).strip()][:3]
    overall_improvements = [str(x).strip() for x in data.get("improvements", []) if str(x).strip()][:3]
    return results, overall_strengths, overall_improvements

def landing():
    _, center, _ = st.columns([1, 2, 1])
    with center:
        st.markdown('<section class="hero"><div class="eyebrow">Your interview practice studio</div><h1>MockMentor AI</h1><p>Practice interviews with a voice interviewer, thoughtful feedback, and a clear view of your progress.</p></section>', unsafe_allow_html=True)
        if st.button("Start your interview", type="primary", use_container_width=True): set_page("setup")
        con = db()
        has_history = con.execute("SELECT 1 FROM interviews WHERE user_id=? LIMIT 1", (st.session_state.user["username"],)).fetchone() is not None
        con.close()
        if has_history and st.button("View performance dashboard", use_container_width=True): set_page("dashboard"); st.rerun()

def setup():
    st.markdown("<div class='eyebrow'>PERSONALIZE YOUR SESSION</div>", unsafe_allow_html=True)
    st.title("Set up your interview")
    st.caption("Choose a role, focus, and difficulty. Uploading a resume is optional.")
    ai_key_available = bool(gemini_api_key())
    with st.form("setup_form"):
        resume = st.file_uploader("Upload your resume (optional)", type=["pdf", "docx", "txt"])
        role = st.selectbox("Job role", ROLES)
        custom_role = st.text_input("Your job role") if role == "Other / Custom" else role
        left, right = st.columns(2)
        difficulty = left.selectbox("Difficulty level", LEVELS, index=1)
        focus = right.selectbox("Interview focus", FOCUSES, index=0)
        if ai_key_available:
            use_gemini = st.checkbox("Use Gemini AI for questions and feedback (sends resume text and answers to Google)")
        else:
            use_gemini = False
            st.caption("AI features are not connected yet. Add a Gemini API key to enable them; the built-in practice and feedback will still work.")
        if st.form_submit_button("Continue to interview", type="primary", use_container_width=True):
            st.session_state.resume_text = ""
            if resume:
                resume_text = extract_resume_text(resume)
                if not resume_text.strip():
                    st.warning("We couldn't read text from that resume. You can continue without it or upload a text-based PDF, DOCX, or TXT file.")
                    return
                st.session_state.resume_name = resume.name
                st.session_state.resume_text = resume_text
            st.session_state.role = custom_role.strip() or "Professional"
            st.session_state.difficulty = difficulty
            st.session_state.focus = focus
            st.session_state.ai_enabled = bool(ai_key_available and use_gemini)
            st.session_state.ai_question_error = False
            st.session_state.ai_feedback_error = False
            if st.session_state.ai_enabled:
                try:
                    st.session_state.questions = generate_ai_questions(
                        st.session_state.role, focus, difficulty, st.session_state.get("resume_text", "")
                    )
                except Exception:
                    st.session_state.questions = QUESTION_BANK[focus][:5]
                    st.session_state.ai_question_error = True
            else:
                st.session_state.questions = QUESTION_BANK[focus][:5]
            if st.session_state.get("resume_text") and not st.session_state.ai_enabled:
                excerpt = re.sub(r"\s+", " ", st.session_state.resume_text).strip()[:180]
                st.session_state.questions[1] = f"Your resume mentions: ‘{excerpt}…’ What was your contribution, and what impact did it have?"
            st.session_state.answers = [""] * len(st.session_state.questions)
            for answer_index in range(len(st.session_state.questions)):
                st.session_state.pop(f"answer_{answer_index}", None)
            st.session_state.q_index = 0
            st.session_state.page = "interview"
            st.rerun()
    if st.button("← Back"): set_page("home"); st.rerun()

def interview():
    questions = st.session_state.questions
    idx = st.session_state.q_index
    if st.session_state.get("ai_question_error") and idx == 0:
        st.info("Gemini could not create questions this time, so this session is using the built-in question set.")
    st.progress(idx / len(questions), text=f"Question {idx+1} of {len(questions)}")
    st.markdown(f"### {st.session_state.role} · {st.session_state.focus} · {st.session_state.difficulty}")
    question = questions[idx]
    st.markdown(f"<div class='question-card'>{html.escape(question)}</div>", unsafe_allow_html=True)
    speech = json.dumps(question)
    components.html(f"""<button onclick='let u=new SpeechSynthesisUtterance({speech});u.rate=0.94;speechSynthesis.cancel();speechSynthesis.speak(u)' style='margin-top:12px;padding:10px 16px;border:0;border-radius:9px;background:#17624e;color:white;font-size:15px;cursor:pointer'>▶ Hear question aloud</button>""", height=55)
    st.caption("Use your browser’s built-in voice to hear the question, then answer below.")
    answer_key = f"answer_{idx}"
    if answer_key not in st.session_state:
        st.session_state[answer_key] = st.session_state.answers[idx]
    prior = st.session_state[answer_key]
    voice_key = f"voice_{idx}_{hashlib.sha1(prior.encode('utf-8')).hexdigest()[:10]}"
    voice_result = VOICE_ANSWER_COMPONENT(
        data={"initial": prior},
        default={"transcript": prior},
        on_transcript_change=lambda: None,
        key=voice_key,
    )
    if voice_result.transcript and voice_result.transcript != prior:
        st.session_state[answer_key] = voice_result.transcript
    st.caption("Or type below. Your browser transcribes speech and may use an online service; the app saves the transcript, not the audio.")
    answer = st.text_area("Your answer", key=answer_key, height=190, placeholder="Speak above or type an example and explain your actions and the result…")
    st.session_state.answers[idx] = answer
    col1, col2 = st.columns([1, 1])
    with col1:
        if idx > 0 and st.button("← Previous question"): st.session_state.q_index -= 1; st.rerun()
    with col2:
        label = "Finish interview" if idx == len(questions)-1 else "Save answer and continue →"
        if st.button(label, type="primary", use_container_width=True):
            if len(answer.strip()) < 8:
                st.warning("Add a little more to your answer before continuing.")
            elif idx < len(questions)-1:
                st.session_state.answers[idx] = answer
                st.session_state.q_index += 1
                st.rerun()
            else:
                feedback_mode = "Rule-based"
                overall_strengths = []
                overall_improvements = []
                if st.session_state.get("ai_enabled"):
                    try:
                        results, overall_strengths, overall_improvements = evaluate_interview_with_ai(
                            st.session_state.answers, questions, st.session_state.role,
                            st.session_state.focus, st.session_state.difficulty,
                        )
                        feedback_mode = "Gemini AI"
                    except Exception:
                        results = [score_answer(a, q) for a, q in zip(st.session_state.answers, questions)]
                        st.session_state.ai_feedback_error = True
                else:
                    results = [score_answer(a, q) for a, q in zip(st.session_state.answers, questions)]
                avg = round(sum(r["score"] for r in results)/len(results), 1)
                strengths = overall_strengths or list(dict.fromkeys(x for r in results for x in r["strengths"]))[:3]
                improvements = overall_improvements or list(dict.fromkeys(x for r in results for x in r["improvements"]))[:3]
                st.session_state.result = {"score":avg,"results":results,"strengths":strengths,"improvements":improvements,"feedback_mode":feedback_mode}
                con=db(); con.execute("INSERT INTO interviews(created_at,role,focus,difficulty,score,strengths,improvements,answers,user_id,questions,feedback_mode) VALUES(?,?,?,?,?,?,?,?,?,?,?)",(datetime.now().isoformat(timespec="seconds"),st.session_state.role,st.session_state.focus,st.session_state.difficulty,avg,json.dumps(strengths),json.dumps(improvements),json.dumps(st.session_state.answers),st.session_state.user["username"],json.dumps(st.session_state.questions),feedback_mode)); con.commit(); con.close()
                st.session_state.page="feedback"; st.rerun()

def feedback():
    result=st.session_state.result
    st.markdown("<div class='eyebrow'>INTERVIEW COMPLETE</div>",unsafe_allow_html=True)
    st.title("Your feedback")
    st.caption(f"{st.session_state.role} · {st.session_state.focus} · {st.session_state.difficulty}")
    st.caption("Feedback by Gemini AI" if result.get("feedback_mode") == "Gemini AI" else "Feedback by the built-in scoring rules")
    if st.session_state.get("ai_question_error") or st.session_state.get("ai_feedback_error"):
        st.info("Gemini was unavailable for part of this session, so the app used its built-in question or scoring rules instead.")
    a,b,c=st.columns(3)
    a.metric("Overall score",f"{result['score']}/10")
    a.progress(min(result['score']/10,1))
    b.metric("Questions answered",f"{len(result['results'])}/{len(result['results'])}")
    c.metric("Focus",st.session_state.focus)
    left,right=st.columns(2)
    with left:
        st.subheader("What went well")
        for x in result["strengths"]: st.success(x)
    with right:
        st.subheader("Ways to improve")
        for x in result["improvements"]: st.info(x)
    with st.expander("Review question-by-question scores"):
        for i,(q,r) in enumerate(zip(st.session_state.questions,result["results"]),1):
            st.markdown(f"**{i}. {q}** · {r['score']}/10")
            st.caption(f"Relevance {r['relevance']}/10 · Communication {r['communication']}/10 · Completeness {r['completeness']}/10")
    one,two=st.columns(2)
    if one.button("Practice again",type="primary",use_container_width=True): set_page("setup"); st.rerun()
    if two.button("View performance dashboard",use_container_width=True): set_page("dashboard"); st.rerun()

def dashboard():
    st.markdown("<div class='eyebrow'>YOUR PRACTICE HISTORY</div>",unsafe_allow_html=True)
    st.title("Performance dashboard")
    con=db(); rows=con.execute("SELECT id,created_at,role,focus,difficulty,score,strengths,improvements,answers,questions,feedback_mode FROM interviews WHERE user_id=? ORDER BY id DESC", (st.session_state.user["username"],)).fetchall(); con.close()
    if not rows:
        st.info("Your dashboard will show your scores and practice history after your first interview.")
        if st.button("Start your first interview",type="primary"): set_page("setup"); st.rerun()
    else:
        df=pd.DataFrame([(r[1],r[2],r[3],r[4],r[5]) for r in rows],columns=["Date","Job role","Focus","Difficulty","Score"])
        a,b,c=st.columns(3)
        a.metric("Interviews completed",len(df)); b.metric("Average score",f"{df.Score.mean():.1f}/10"); c.metric("Best score",f"{df.Score.max():.1f}/10")
        st.subheader("Score over time")
        chart=df.iloc[::-1].copy(); chart["Interview"]=range(1,len(chart)+1)
        st.line_chart(chart.set_index("Interview")["Score"],y_label="Score out of 10")
        st.subheader("Recent interviews")
        df["Date"]=pd.to_datetime(df["Date"]).dt.strftime("%b %d, %Y · %I:%M %p")
        st.caption("Select an interview row to open its individual report.")
        selected_table=st.dataframe(df,use_container_width=True,hide_index=True,key="interview_history",on_select="rerun",selection_mode="single-row")
        selected_rows=selected_table.selection.rows
        if selected_rows:
            record=rows[selected_rows[0]]
            st.divider()
            st.subheader("Individual interview report")
            st.caption(f"{pd.to_datetime(record[1]).strftime('%b %d, %Y · %I:%M %p')} · {record[2]} · {record[3]} · {record[4]}")
            if len(record) > 10 and record[10]:
                st.caption(f"Evaluation: {record[10]}")
            st.metric("Overall score",f"{record[5]}/10")
            try:
                strengths=json.loads(record[6] or "[]")
            except (TypeError,ValueError):
                strengths=[]
            try:
                improvements=json.loads(record[7] or "[]")
            except (TypeError,ValueError):
                improvements=[]
            left,right=st.columns(2)
            with left:
                st.markdown("#### What went well")
                for item in strengths: st.success(item)
                if not strengths: st.info("No strengths were saved for this interview.")
            with right:
                st.markdown("#### What to improve")
                for item in improvements: st.info(item)
                if not improvements: st.info("No improvement notes were saved for this interview.")
            try:
                answers=json.loads(record[8] or "[]")
            except (TypeError,ValueError):
                answers=[]
            if answers:
                with st.expander("Review answers"):
                    try:
                        saved_questions=json.loads(record[9] or "[]")
                    except (TypeError,ValueError):
                        saved_questions=[]
                    for index,answer in enumerate(answers,1):
                        st.markdown(f"**Answer {index}**")
                        if index <= len(saved_questions):
                            st.caption(saved_questions[index-1])
                        st.write(answer or "No answer saved.")
    if st.button("← Back to home"): set_page("home"); st.rerun()

def main():
    db().close()
    if not st.session_state.get("user"):
        authenticate()
        return
    if "page" not in st.session_state: st.session_state.page="home"
    left, right = st.columns([5, 1])
    with left:
        st.caption(f"Signed in as **{st.session_state.user['display_name']}** · Your practice history is private to this account.")
    with right:
        if st.button("Sign out", use_container_width=True):
            st.session_state.clear()
            st.rerun()
    page=st.session_state.page
    if page=="home": landing()
    elif page=="setup": setup()
    elif page=="interview": interview()
    elif page=="feedback": feedback()
    elif page=="dashboard": dashboard()

main()
