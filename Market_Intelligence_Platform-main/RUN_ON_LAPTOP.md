# Run the dashboard on your laptop

You only need this to view the dashboard. The data is already in the project, so
you do **not** need to run the pipeline, install PyTorch or have a GPU.

## 1. Install Python

Install Python 3.11 or 3.12 from https://www.python.org/downloads/.
On Windows, tick **"Add python.exe to PATH"** in the installer.

## 2. Unzip the project and open a terminal in that folder

The folder is the one that contains `app.py`.
Windows: open it in File Explorer, click the address bar, type `powershell`, press Enter.

## 3. Install (one time)

**Windows (PowerShell)**
```powershell
python -m venv .venv
.venv\Scripts\python -m pip install --upgrade pip
.venv\Scripts\python -m pip install -r requirements-dashboard.txt
copy .env.example .env
notepad .env
```

**macOS / Linux**
```bash
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements-dashboard.txt
cp .env.example .env
nano .env
```

In `.env`, replace `your_groq_key_here` with a key from https://console.groq.com
and save. Without a key the screener, comparison tables, charts and
cross-company searches still work; AI summaries, AI analysis and most chat
answers do not.

## 4. Start it (every time)

Windows: `.venv\Scripts\python -m streamlit run app.py`

macOS / Linux: `.venv/bin/python -m streamlit run app.py`

Your browser opens http://localhost:8501. Stop the app with `Ctrl+C`.

## Optional

- **Better chat search** (large download, about 1 GB or more):
  `pip install sentence-transformers` inside `.venv`. Without it the app matches
  evidence by shared words instead of meaning.
- **Run the tests:** `pip install pytest`, then `python -m pytest tests -q`
  (both with the `.venv` Python). No API key is needed.

## If something goes wrong

| Problem | Fix |
|---|---|
| `python` is not recognised | Reinstall Python with "Add to PATH" ticked, or use `py` in place of `python`. |
| `No module named streamlit` | Use the `.venv` Python shown above, and repeat step 3. |
| Port 8501 is busy | Add `--server.port 8502` to the start command. |
| "Groq API key missing" | Check that the file is named `.env` (not `.env.txt`), then restart. |
