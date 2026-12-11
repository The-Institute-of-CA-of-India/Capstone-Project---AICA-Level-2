# Deploying FinSight

FinSight is a standard Streamlit app. It runs anywhere Python 3.12+ runs. No setting is mandatory: without keys, the AI text uses offline templates and work is saved for the session only.

## Option A: Streamlit Community Cloud (free, about 10 minutes)
1. Put this folder in a GitHub repository (your own repository, or a fork).
2. Go to https://share.streamlit.io, choose **Continue with GitHub**, then **Create app**.
3. Fill in:
   - **Repository:** your repository
   - **Branch:** `main`
   - **Main file path:** `<this folder>/app.py`, for example `AICA-L2-Batch-116-Nilesh-Ladha/app.py`
4. Under **Advanced settings**, set Python **3.12** and add your **Secrets**:
   ```
   GEMINI_API_KEY = "your-gemini-key"
   SUPABASE_URL = "https://xxxx.supabase.co"   # optional, see SUPABASE_SETUP.md
   SUPABASE_KEY = "sb_secret_..."              # optional
   ```
5. Click **Deploy**. The first build takes 3–5 minutes. If the repository is private, allow Streamlit access to private repositories.

## Option B: Docker (any server, for example an organisation's own cloud)
```
docker build -t finsight .
docker run -p 8501:8501 -e GEMINI_API_KEY=<key> finsight
```
Then open `http://<server>:8501`.

## Option C: Windows laptop
Double-click `run_app.bat`. The first run installs packages; after that it starts in seconds.

## Settings
| Setting | Purpose |
|---|---|
| `GEMINI_API_KEY` | Enables AI commentary and chat. Get a free key at https://aistudio.google.com/apikey |
| `GEMINI_MODEL` | Optional: overrides the commentary model |
| `SUPABASE_URL`, `SUPABASE_KEY` | Optional: cloud saving of the review trail (see `SUPABASE_SETUP.md`) |
| `AI_CALLS_PER_SESSION` | Optional: AI calls allowed per visitor (default 25) |

**Free-tier notes:**
- Google limits free requests per model (for example 20 a day for Gemini 4 Hydrogen and 500 for Flash-Lite). The app uses only models with a free allowance and falls back automatically.
- Streamlit apps and free Supabase projects sleep when unused. Opening the app wakes it in about 30 seconds.

**Never commit** `.env`, `.streamlit/secrets.toml` or any key to GitHub.
