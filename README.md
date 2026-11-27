# MockMentor AI

A group interview practice app based on the supplied project synopsis. Create an account or sign in, then practice with interview setup, five questions, feedback, and a performance dashboard. When Gemini is configured and the user opts in, it generates tailored questions and evaluates interview answers with AI. Without Gemini, the app continues to work with built-in questions and rule-based feedback. Users can speak their answers for browser speech-to-text or type them. Each account sees only its own interview history. Use SQLite on your computer, or configure PostgreSQL for an online deployment.

## Run on Windows

1. Install Python 3.10 or newer and make sure the Python launcher (`py`) is available.
2. Double-click `run_windows.bat`.
3. Wait for setup to finish. The app opens at `http://localhost:8501`.
4. On first use, create an account with a unique username and password. Each group member should use their own account and keep their password private. Anshika's existing interview records are assigned to the `anshika` username; she should create that account to see them.
5. Select **Start your interview**, choose job role, difficulty, and interview focus, and optionally upload your resume.

The question player uses your browser's built-in text-to-speech. Spoken answers are transcribed using the browser's Web Speech API; browser support and microphone permission are required, and some browsers may process speech online. The app saves the resulting transcript, not the audio. When Gemini is configured, a user can opt in to send the extracted resume text and interview answers to Google's Gemini API for question generation and feedback. The app does not send that material to Gemini unless the user selects the opt-in checkbox. Gemini feedback is saved with the interview and marked in the report. If Gemini is not configured or a request fails, the app uses its built-in question bank and rule-based feedback. Passwords are stored as salted hashes. When running locally, the database file on that computer is not encrypted.

## Enable Gemini AI

1. Create a Gemini API key in [Google AI Studio](https://aistudio.google.com/app/apikey).
2. For local use, create `.streamlit/secrets.toml` in this project and add:

   ```toml
   GEMINI_API_KEY = "paste-your-key-here"
   GEMINI_MODEL = "gemini-3.8-flash"
   ```

3. For Streamlit Community Cloud, open your app's **Settings → Secrets** and add the same two lines there. Do not put the key in `app.py`, GitHub, or a file you share.
4. Install the updated packages by running `python -m pip install -r requirements.txt`, then restart the app. On Streamlit Cloud, push the updated `app.py` and `requirements.txt`; the app rebuilds automatically.
5. During interview setup, select the Gemini checkbox to use AI. Resume text and answers are then sent to Google's API. API usage may be subject to Google's limits and pricing; check the AI Studio account before sharing the app.

## Publish a shared online version

1. Create a PostgreSQL project with Supabase and copy its connection string from **Connect**. Use the session pooler connection string if the direct host is not reachable from your network, and ensure the URL uses SSL (`sslmode=require`).
2. Create a GitHub repository and add the project files. Do **not** upload `mockmentor.db`, `.venv`, or `.streamlit/secrets.toml`; these are excluded by `.gitignore`.
3. In Streamlit Community Cloud, connect GitHub and create an app from this repository with `app.py` as the entrypoint.
4. In the app's **Advanced settings → Secrets**, add:

   ```toml
   DATABASE_URL = "your Supabase PostgreSQL connection string"
   ```

5. Share the resulting `streamlit.app` link. Each member creates their own account; the hosted database keeps their practice histories separate and available across visits.

Without `DATABASE_URL`, the app uses local SQLite. Streamlit Community Cloud does not guarantee persistence for local files, so configure PostgreSQL before members start saving interviews online.

## Manual setup

From this folder, run `py -m venv .venv`, activate it with `.venv\Scripts\activate`, install dependencies with `python -m pip install -r requirements.txt`, then start with `python -m streamlit run app.py`.
