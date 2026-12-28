# Ashford Legal Management System

CSE370 Database Systems Lab project (Fall 2026). Flask + MySQL, raw SQL only (no ORM),
plain HTML/CSS/JS front end.

## Features

| # | Feature | Who | Where |
|---|---------|-----|-------|
| 1 | Case Type and Fee Management | Admin | `/admin/case-types` |
| 2 | Lawyer Directory Management | Admin | `/admin/lawyers` |
| 3 | Client Registration | Admin | `/admin/clients` |
| 4 | Case Registration | Client | `/cases/` |
| 5 | Case Assignment | Managing Partner | `/partner/cases` |
| 6 | Doc Review Application (PDF upload) | Client | `/doc-reviews/` |
| 8 | Leave Application | General Attorney | `/attorney/leave` |
| 9 | Leave Approval or Rejection | Managing Partner | `/partner/leave` |
| 10 | Master Case Dashboard (and mark case Done) | All roles | `/dashboard/` |
| 13 | Client Feedback | Client writes, Managing Partner reads | `/cases/`, `/partner/feedback` |
| 11 | Consultation Scheduler | Client books, lawyer views | `/consultations/` |
| 12 | Invoice Payment (simulated in-app payment, Admin verifies) | Client, Admin | `/payments/due`, `/payments/admin` |
| 7 | Doc Review Execution | General Attorney | `/attorney/reviews` |

All 13 features are built (see `docs/design/feature_map_updated.pdf`).

## Setup

Requires Python 3.10+ and MySQL 8.0.16+ (CHECK constraints are enforced from 8.0.16).

```bash
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt

mysql -u root -p < sql/schema.sql    # creates the ashford_legal database (18 tables)
mysql -u root -p < sql/seed.sql      # demo data; prints nothing when all checks pass
python gen_hashes.py --check         # confirms the demo password hashes are valid

python -c "import secrets; print(secrets.token_hex(32))"   # use as SECRET_KEY
export SECRET_KEY=<that value> DB_USER=root DB_PASSWORD=<your mysql password>
flask --app app run                  # http://127.0.0.1:5000
```

Settings are read from environment variables (see `config.py`).

### Setup on XAMPP (Windows)

1. In the XAMPP Control Panel, open MySQL **Config → my.ini**. Under `[mysqld]` set `max_allowed_packet=64M`, then start MySQL.
2. In PowerShell, inside the project folder:

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
cmd /c "C:\xampp\mysql\bin\mysql.exe -u root < sql\schema.sql"
cmd /c "C:\xampp\mysql\bin\mysql.exe -u root < sql\seed.sql"
python -c "import secrets; print(secrets.token_hex(32))"
$env:SECRET_KEY="paste the value printed above"
$env:DB_USER="root"
$env:DB_PASSWORD=""
flask --app app run
```

This assumes XAMPP's default root account with no password. Running `schema.sql` erases existing data.

## Demo logins (password for all: `ChangeMe123!`)

| Email | Role |
|-------|------|
| donna.paulsen@ashfordlegal.test | Admin |
| walter.gillis@gillisindustries.test | Client (Gillis Holdings) |
| charles.forstman@forstmancapital.test | Client (Forstman Capital) |
| daniel@mckernenmotors.test | Client (McKernen Motors) |
| mike.ross@ashfordlegal.test | General Attorney |
| rachel.zane@ashfordlegal.test | General Attorney |
| harvey.specter@ashfordlegal.test | Managing Partner |

## Demo script (all 13 features)

Run `schema.sql` and `seed.sql` first. Password for every demo account: `ChangeMe123!`.

| Order | Feature | Log in as | Do this |
|---|---|---|---|
| 1 | 1 Case types | Admin | Add a type and change its fee. Try deleting Corporate (refused). |
| 2 | 2 Lawyers | Admin | Add a lawyer with two expertise fields, then remove them. Try removing Mike (refused). |
| 3 | 3 Clients | Admin | Register a client. Register the same email again (refused). |
| 4 | 4 Case registration | Charles | Register a case and attach a PDF. It is Pending with payment Due; Harvey and the assigned attorney can download the file. |
| 5 | 5 Assignment | Harvey | Assign that case to Mike. |
| 6 | 6 Doc review | Charles | Upload a PDF (max 5 MB). |
| 7 | 12 Payment | Charles, then Admin | Pay both invoices under Invoices due; verify them under Payments. |
| 8 | 7 Review execution | Mike | Accept the review, download the PDF, send feedback. |
| 9 | 10 Dashboard | Mike, Charles, Admin | Compare what each sees. As Mike, mark the case Done. |
| 10 | 13 Feedback | Charles, then Harvey | Rate the Done case. Harvey reads it under Feedback. |
| 11 | 8 Leave application | Mike | Apply with two reasons. |
| 12 | 9 Leave decision | Harvey | Approve or reject it. |
| 13 | 11 Consultations | Charles, then Mike | Pick Mike and click Book on a slot. It shows Booked to everyone. Mike gets a notification and sees the client’s name. |

### Extra checks to show

- Harvey can decline a Pending case with a reason; the client sees it, and the invoice is Cancelled or Refunded.

- Leave policy: approving leave asks Harvey to reassign each Ongoing case. He can also reassign from Assign cases.

- Mark Done appears only after the case invoice is Paid.
- A client can cancel an upcoming consultation and cannot hold two at the same time.
- Lawyers only view consultations. Approving leave moves bookings to a free colleague, or removes them.
- Everyone has "Change password"; the Admin has "Reset passwords".

5 wrong passwords lock a login for 15 minutes (restarting the app clears it).

## Tests

```bash
python -m unittest discover -s tests -v
```

The tests run the real app against an in-memory SQLite copy of the schema and seed. SQLite is a
stand-in, so also run the app once against real MySQL.

## Project layout

```
app.py, config.py, db.py       app factory, settings, database connection
access.py, security.py         role checks, CSRF and security headers
documents.py, text_keys.py     PDF handling, text comparison
routes/                        one file per area; all raw SQL is here
templates/, static/            pages, stylesheet, scripts
sql/                           schema.sql and seed.sql
tests/                         runs against a SQLite stand-in
docs/design/                   EER and schema diagrams (.png + .drawio), feature map
PROJECT_GUIDE.md               walkthrough of the whole project
DATABASE_GUIDE.md              MySQL and database walkthrough
VIVA.md                        SQL notes
```

## Design notes

- Doc review documents are PDFs uploaded from the client's device and stored in the database
  (`DOC_REVIEW.document_data`, a LONGBLOB), so the file, its invoice and its review are saved
  in one transaction. Limit: 5 MB. `max_allowed_packet` must be well above 5 MB (see XAMPP setup).
  Files are downloaded, never shown inline.

- `USER.password_hash` exists in the real database for login but is intentionally left out of the
  EER and schema diagrams (faculty said it is not needed there).
- `PAYMENT.admin_id` is NULL-able and `PAYMENT.verified_at` was added: the client pays inside the app (simulated, no card data), which saves the
  payment as unverified (`admin_id` and `verified_at` NULL) while the invoice stays Due. An Admin then
  verifies it (both columns set, invoice Paid in the same transaction) or rejects it (the payment and its
  MAKES rows are deleted so the client can pay again). A CHECK keeps the two columns NULL together or set
  together. The diagrams in `docs/design/` show these columns.
