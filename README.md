# Squad Titan — Rise Together

A responsive Squad Titan public site and a small FastAPI project workspace. The public site presents the five member profiles, three projects, SandAway concept, and the seven career explorations from the supplied presentations. The private workspace at `/workspace` supports product stage updates, project/member CRUD, shared notes, and project documents.

## Run locally

1. Install Python 3.10 or newer.
2. In this directory, install the requirements:

   ```powershell
   python -m pip install -r requirements.txt
   ```

3. Set separate workspace passwords in the PowerShell window you will use to run the server:

   ```powershell
   $env:SQUAD_ADMIN_PASSWORD = 'choose-a-private-admin-password'
   $env:SQUAD_MEMBER_PASSWORD = 'choose-a-private-member-password'
   python -m uvicorn server:app --reload
   ```

4. Open `http://127.0.0.1:8000` for the public website or `http://127.0.0.1:8000/workspace` for the sign-in page. Sign in as `admin` or `member` with the corresponding password.

The API creates a local SQLite database (`squad_titan.sqlite3`) and document folder (`project_documents`) on first launch. Set `SQUAD_DB_PATH` to choose a different database file. These generated data files are intentionally kept out of source control. Credentials are not included in the project; the server rejects sign-in until both role passwords have been configured.

## Workspace access

- **Admin:** create, edit and delete members and projects; update SandAway stages and notes; upload, download and delete documents; add and read shared contributions.
- **Squad member:** view the workspace data; add and read shared contributions; upload and download documents. Stage changes and member/project management are admin-only.
- **Public visitor:** browse the public site. Workspace data and document downloads require sign-in.

The workspace uses an eight-hour in-memory bearer session. Restarting the server signs everyone out. For an internet-facing deployment, place it behind HTTPS and a persistent session/user service before sharing confidential files.

## Product and source accuracy

SandAway is described as a product concept; proposed benefits are marked as unvalidated. Component descriptions explain intended roles without claiming exact electrical specifications. Career information follows `fireside chat (2).pptx`; member profile content follows `Pink and White Illustrated Creative Portfolio Presentation.pptx`. The poster image is included as the product reference.
