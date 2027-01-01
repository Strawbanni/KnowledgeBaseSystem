# Knowledge Base

A Google Docs-style knowledge base built with Python (Flask) and MySQL.

- **Users:** sign-up, sign-in, profile and password. Administrators can add, edit and deactivate accounts and reset passwords.
- **Knowledge bases:** create, edit, delete, search, and share with other users as viewer or editor.
- **Documents:** rich-text editor with autosave, outline, copy, move, print and delete. Every document belongs to a knowledge base, and MySQL itself enforces this.

## Setup

Run these in PowerShell from this folder.

1. Install the dependencies: `.venv\Scripts\python -m pip install -r requirements.txt`
2. Copy `.env.example` to `.env`, then set `SECRET_KEY` and your MySQL details.
3. Create the database and tables: `.venv\Scripts\python -m flask --app kbs init-db`
4. Create an administrator: `.venv\Scripts\python -m flask --app kbs create-admin`
5. Start the app: `.venv\Scripts\python -m flask --app kbs run`, then open http://127.0.0.1:5000

`flask run` is a development server. To deploy, use a WSGI server such as Waitress behind HTTPS and set `SESSION_COOKIE_SECURE=true`.

## Access

| | Viewer | Editor | Owner |
|---|---|---|---|
| Read documents | yes | yes | yes |
| Create, edit, copy, move and delete documents | | yes | yes |
| Share, edit or delete the knowledge base | | | yes |

Administrators manage accounts. They do not automatically get access to other people's knowledge bases.

## Tests

`.venv\Scripts\python -m pytest`

Tests use the MySQL server from `.env`, in a temporary `kb_test_<pid>` database that is dropped afterwards. The MySQL user needs permission to create and drop databases.

## Notes

- `init-db` creates missing tables but does not alter existing ones. Add Alembic before changing `models.py` on a database you want to keep.
- The editor (Quill 2.0.3) loads from the jsDelivr CDN, so editing needs internet access.
