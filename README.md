# SkillSwap Lanka

A Flask-powered community platform to exchange skills, discover local jobs and exchange useful items across Sri Lanka.

## Run locally
```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python app.py
```
Open http://127.0.0.1:5000.

## Deploy publicly on Render
This repository includes a Render Blueprint in `render.yaml`. In Render, choose **New → Blueprint**, connect this GitHub repository, and apply the blueprint. Render will build the Flask app and provide a public `.onrender.com` URL.

**Important database note:** this starter currently uses SQLite in the app directory. Render's free web service has an ephemeral filesystem, so user accounts and posts may be lost when the service restarts or redeploys. Before inviting real users, migrate the database to managed PostgreSQL or use a paid persistent disk. Never put passwords or secret keys in the repository.
