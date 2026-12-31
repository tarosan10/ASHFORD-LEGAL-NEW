# Ashford Legal: Project Guide

Read this top to bottom once, then use it as a map. Keep the code open beside it.

**Contents:** 1 Big picture · 2 Architecture · 3 File map · 4 Core files · 5 Database · 6 Features · 7 Every button · 8 Every URL and function · 9 SQL ideas · 10 Security · 11 Front end · 12 Tests · 13 Making changes · 14 Viva questions · 15 Known limits · 16 Study plan · 17 Transactions and ACID

---

## 1. Big picture

A web portal for a law firm. Clients file cases, send documents for review, book consultations and pay. The firm assigns lawyers, verifies payments and manages leave.

| Role | Demo login (password `ChangeMe123!`) | Can do |
|---|---|---|
| Admin | donna.paulsen@ashfordlegal.test | Case types, lawyers, clients, payments, password resets |
| Client | walter.gillis@gillisindustries.test (also charles.forstman@forstmancapital.test, daniel@mckernenmotors.test) | Cases, doc reviews, consultations, payments, feedback |
| General Attorney | mike.ross@ashfordlegal.test, rachel.zane@ashfordlegal.test | Doc reviews, mark cases Done, leave, see bookings |
| Managing Partner | harvey.specter@ashfordlegal.test | Assign, reassign, decline cases, decide leave, read feedback |

**Stack:** Python + Flask, MySQL/MariaDB (XAMPP), raw SQL with `%s` placeholders (no ORM), Jinja2 HTML templates, one CSS file, two small JavaScript files. Setup commands are in `README.md`.

---

## 2. Architecture

```
Browser (HTML form or link)
   |  HTTP request
   v
app.py  ->  security.verify_csrf()  ->  access.drop_removed_account()
   |
   v
routes/<area>.py   (role decorator checks who you are, then the function runs)
   |  raw SQL through db.get_connection()
   v
MySQL database ashford_legal (17 tables, 1 view)
   |  rows
   v
templates/<area>/<page>.html  (Jinja fills in the rows)
   |
   v
HTML back to the browser, styled by static/css/style.css
```

There is no separate API and no model layer. **Each route function validates input, runs SQL, and renders a page or redirects.**

### Follow one click: a client presses "Book"

1. `templates/consultations/index.html` holds a `<form>` with hidden fields `lawyer_id`, `consult_date`, `start_time` and a CSRF token.
2. The browser POSTs to `/consultations/book`.
3. `security.verify_csrf` compares the token with the one in the session. A mismatch gives error 400.
4. `access.drop_removed_account` checks the logged-in user still exists.
5. `routes/consultations.py`, function `book()`: rejects non-clients (403) and checks the slot is one that `upcoming_slots()` generated.
6. It locks the CLIENT and GENERAL_ATTORNEY rows with `FOR UPDATE`, then checks for a clash and for approved leave.
7. It runs `INSERT INTO CONSULTATION`, then `conn.commit()`.
8. It flashes a message and redirects to `/consultations/`, where `index()` reads the bookings again and the slot shows as booked.

Every other button follows the same pattern. Redirecting after a POST stops a page refresh from submitting twice.

### Flask ideas used
- **Blueprint:** each file in `routes/` is a group of URLs with a prefix (`bp = Blueprint(...)`). `app.py` registers them all.
- **Decorator:** `@bp.route(...)` connects a URL to a function. `@client_required` under it blocks other roles.
- **session:** a signed cookie holding `user_id`, `role`, `lawyer_type`, `user_name` and the CSRF token.
- **role and lawyer_type:** not stored in any table. The `USER_ROLE` view derives them from the subclass tables, and login copies them into the session.
- **url_for('partner.cases'):** builds a URL from "blueprint.function".
- **flash():** a one-time message shown on the next page.

---

## 3. File map

| Path | What it is |
|---|---|
| `app.py` | Builds the Flask app, registers blueprints, error pages |
| `config.py` | Settings from environment variables (secret key, database, fee, upload size) |
| `db.py` | `get_connection()`, the only place the database is opened |
| `access.py` | Who is logged in and which role may open a page |
| `security.py` | CSRF protection and security headers |
| `documents.py` | Checks uploaded PDFs and sends downloads |
| `leave_status.py` | Who is on leave today |
| `login_limit.py` | Locks a login after 5 failures |
| `text_keys.py` | Compares text ignoring capitals and accents |
| `gen_hashes.py` | Makes and checks the demo password hashes |
| `requirements.txt` | Flask and mysql-connector-python |
| `routes/auth.py` | Login, logout, `/` redirect |
| `routes/account.py` | Change password, Admin reset |
| `routes/admin.py` | Features 1, 2, 3 |
| `routes/cases.py` | Features 4 and 13 (client side), case documents |
| `routes/partner.py` | Features 5, 9, 13 (reading), reassign, decline |
| `routes/doc_reviews.py` | Feature 6 |
| `routes/attorney.py` | Features 7, 8, mark Done |
| `routes/dashboard.py` | Feature 10 |
| `routes/consultations.py` | Feature 11 |
| `routes/payments.py` | Feature 12 |
| `routes/client.py` | Client home page |
| `templates/base.html` | Shared layout: sidebar, top bar, messages |
| `templates/<area>/` | One folder of pages per area |
| `templates/icons.html`, `leave_badge.html`, `case_documents.html` | Small reusable pieces (Jinja macros) |
| `templates/error.html`, `login.html` | Error page and sign-in page |
| `static/css/style.css` | All styling, light and dark themes |
| `static/js/app.js`, `theme.js` | Menu, sidebar, message close, dark mode |
| `sql/schema.sql` | Drops and creates the database (17 tables) |
| `sql/seed.sql` | Demo data, followed by 16 verification queries |
| `tests/` | Automated tests |
| `docs/design/` | EER and schema diagrams (.png and .drawio), feature map |
| `README.md`, `VIVA.md` | Setup and demo script; every query with a short explanation |

---

## 4. Core files

### `app.py`
`create_app()` loads `config`, calls `init_security`, adds `current_user` to all templates, runs `drop_removed_account` before each request, registers the blueprints and maps errors (400, 403, 404, 405, 413, 500) to `error.html`. Unexpected errors are logged, and the browser sees only a friendly page.

### `db.py`
`get_connection()` opens a connection with **autocommit off**. Nothing is saved until `conn.commit()`. Routes use `try / finally: conn.close()`, often with `rollback()` to undo unfinished work.

### `access.py`
- `role_required(role, lawyer_type)` builds the decorators `admin_required`, `client_required`, `attorney_required`, `partner_required`. Not logged in: redirect to login. Wrong role: 403.
- `login_required`: any signed-in user; the function then decides what they see.
- `current_user()`: details for the sidebar. `home_endpoint()`: which home page suits the role.
- `drop_removed_account()`: logs out a user whose account was deleted.

### `security.py`
`csrf_token()` makes a random token per session. `verify_csrf()` rejects POSTs without it. `add_security_headers()` sets the Content Security Policy (no inline scripts or styles), blocks framing and disables caching of dynamic pages.

### `documents.py`
`check_pdf(upload)` requires a `.pdf` name, at most 5 MB, not empty, starting with `%PDF-`. `pdf_download()` always sends the file as a download.

### `login_limit.py`
Keeps failed attempts in memory per (email, IP). `is_locked`, `record_failure`, `clear`. Restarting the app clears it.

---

## 5. Database

| Table | Holds | Key points |
|---|---|---|
| USER | Login data for everyone | email is UNIQUE; only the password hash is stored |
| ADMIN | Admins | office_extension |
| CLIENT | Client companies | company name, address, phone |
| LAWYER | All lawyers | monthly_salary, registration_number (unique) |
| LAWYER_EXPERTISE | Fields of expertise | multivalued attribute; key (user_id, field) |
| GENERAL_ATTORNEY | Subtype of LAWYER | desk_number (unique) |
| MANAGING_PARTNER | Subtype of LAWYER | appointed_date |
| CASE_TYPE | Kinds of case and fee | type_name UNIQUE |
| INVOICE | One bill | Due, Paid, Cancelled, Refunded |
| CASE | A legal case | Pending, Ongoing, Done, Declined |
| CASE_DOCUMENT | PDFs attached to a case | many per case |
| DOC_REVIEW | A document to review | Pending, In Review, Completed; PDF stored inside |
| CONSULTATION | A booked slot | client, lawyer, date, start, end |
| FEEDBACK | Client rating of a case | rating 1 to 5; one per case |
| PAYMENT | Payment of one invoice | admin_id NULL until verified |
| LEAVE_REQUEST | A leave application | Pending, Approved, Rejected |
| LEAVE_REASONS | Reasons for leave | multivalued attribute |

**Inheritance:** USER splits into ADMIN, CLIENT, LAWYER. LAWYER splits into GENERAL_ATTORNEY, MANAGING_PARTNER. A subtype row shares the parent's `user_id`, which is both its primary key and a foreign key.

**One-to-one links** are enforced by UNIQUE: `CASE.invoice_id`, `DOC_REVIEW.invoice_id`, `PAYMENT.invoice_id`, `FEEDBACK.case_id`.

**CHECK constraints** stop impossible states, for example a Pending case with an attorney, or a Completed review without feedback. No foreign key cascades, so a row in use cannot be deleted.

**Invoice life:** Due, then Paid (Admin verifies). If a case is declined: Cancelled (was unpaid) or Refunded (was paid).

**Case life:** Pending, then Ongoing (assigned), then Done. Or Pending, then Declined.

---

## 6. Features

### Feature 1: Case types and fees (Admin)
- **Page:** `/admin/case-types` · `templates/admin/case_types.html`
- **Code:** `routes/admin.py`: `case_types`, `save_case_type`, `delete_case_type`, `parse_money`
- **Buttons:** Add, Save, Delete
- **SQL:** list with `LEFT JOIN CASE` and `COUNT`; `INSERT` / `UPDATE CASE_TYPE`; delete guarded by `NOT EXISTS`
- **Rules:** unique name; fee above 0. Changing a fee never changes old invoices, because `INVOICE.amount` is its own copy.

### Feature 2: Lawyer directory (Admin)
- **Page:** `/admin/lawyers` · `templates/admin/lawyers.html`
- **Code:** `routes/admin.py`: `lawyers`, `delete_lawyer`, `SUBTYPE_INSERT`
- **Buttons:** Add lawyer, Remove
- **SQL (one transaction):** USER, then LAWYER, then the subtype table, then one LAWYER_EXPERTISE row per field
- **Rules:** removal only if the lawyer has no cases, reviews, consultations or leave; child rows are deleted first.

### Feature 3: Client registration (Admin)
- **Page:** `/admin/clients` · `templates/admin/clients.html`
- **Code:** `routes/admin.py`: `clients`, `CLIENT_FIELDS`
- **Button:** Register client
- **SQL (one transaction):** `INSERT USER`, then `INSERT CLIENT` using `lastrowid`

### Feature 4: Case registration (Client)
- **Pages:** `/cases/new`, `/cases/` · `templates/cases/new.html`, `index.html`
- **Code:** `routes/cases.py`: `new`, `index`, `visible_documents`, `case_document`
- **Button:** Register case
- **SQL (one transaction):** read the fee, `INSERT INVOICE` (Due), `INSERT CASE` (Pending), `INSERT CASE_DOCUMENT` per PDF
- **Rules:** at most 3 PDFs of 5 MB; the fee comes from the database, never the form.

### Feature 5: Case assignment (Managing Partner)
- **Page:** `/partner/cases` · `templates/partner/cases.html`
- **Code:** `routes/partner.py`: `cases`, `assign`, `reassign`, `reassign_case`, `decline`, `DECLINE_REASONS`
- **Buttons:** Assign, Reassign, Decline case
- **Assign:** one guarded `UPDATE` sets attorney_id, partner_id, assigned_date and status Ongoing together. The attorney must have no current or upcoming approved leave.
- **Reassign:** the same idea for an Ongoing case, to a different attorney.
- **Decline:** Pending cases only, needs a reason and explanation. Refused while a payment awaits verification. The invoice becomes Cancelled or Refunded. The client reads the reason on My cases.

### Feature 6: Doc review application (Client)
- **Pages:** `/doc-reviews/`, `/doc-reviews/new`, `/doc-reviews/<id>` · `templates/doc_reviews/`
- **Code:** `routes/doc_reviews.py`: `index`, `new`, `detail`, `document`
- **Button:** Submit for review
- **SQL (one transaction):** `INSERT INVOICE` (fee from `config.DOC_REVIEW_FEE`, default 50), `INSERT DOC_REVIEW` (Pending, PDF as LONGBLOB)

### Feature 7: Doc review execution (General Attorney)
- **Pages:** `/attorney/reviews`, `/attorney/reviews/<id>` · `templates/attorney/reviews.html`, `review.html`
- **Code:** `routes/attorney.py`: `reviews`, `review`, `document`, `accept`, `complete`
- **Buttons:** Accept, Accept this review, Submit feedback
- **Rules:** only Pending reviews with a **Paid** invoice are offered. `accept` is a guarded `UPDATE`, so two attorneys cannot both take one. `complete` sets status, feedback and completed_at in one statement.

### Feature 8: Leave application (General Attorney)
- **Page:** `/attorney/leave` · `templates/attorney/leave.html`
- **Code:** `routes/attorney.py`: `leave`
- **Button:** Submit request
- **SQL (one transaction):** `INSERT LEAVE_REQUEST`, then one `LEAVE_REASONS` row per reason
- **Rules:** not in the past; end not before start; 1 to 3 different reasons on the form; no overlap with a Pending or Approved request.

### Feature 9: Leave approval or rejection (Managing Partner)
- **Page:** `/partner/leave` · `templates/partner/leave.html`
- **Code:** `routes/partner.py`: `leave`, `decide_leave`, `cover_consultations`, `reassign_case`
- **Buttons:** Approve, Reject
- **Reject:** needs a reason, which the attorney sees.
- **Approve (one transaction):** every Ongoing case needs a new attorney, or nothing changes. Upcoming bookings in the leave dates move to a free colleague, or are removed, and Harvey is told whom to phone.

### Feature 10: Case dashboard (everyone)
- **Page:** `/dashboard/` · `templates/dashboard/index.html`
- **Code:** `routes/dashboard.py`: `index`
- **Button:** Mark Done (attorney only, own Ongoing case, invoice Paid; handled by `attorney.mark_done`)
- **Who sees what:** Admin and Managing Partner see all; a client sees their own; an attorney sees assigned cases. One `WHERE` clause does this.

### Feature 11: Consultation scheduler (Client books)
- **Page:** `/consultations/` · `templates/consultations/index.html`
- **Code:** `routes/consultations.py`: `upcoming_slots`, `clock`, `index`, `book`, `cancel`, `new_booking_count`
- **Buttons:** Book, Cancel booking
- **Slots:** one hour at 10, 11, 12, 14, 15, 16; Sunday to Thursday; next 7 working days. Slots are generated in Python; only bookings are stored.
- **Rules:** no double booking of a lawyer or a client; not on approved leave. Only clients book or cancel. Lawyers see a "new" badge, remembered with a cookie.

### Feature 12: Invoice payment (Client pays, Admin verifies)
- **Pages:** `/payments/due`, `/payments/admin`, `/payments/admin/<invoice_id>/record` · `templates/payments/`
- **Code:** `routes/payments.py`: `client_due`, `pay`, `admin_list`, `admin_verify`, `admin_reject`, `admin_record`, `_form_data`
- **Buttons:** Pay now, Verify, Reject, Record offline payment, Record verified payment
- **Flow:** `pay` inserts PAYMENT (unverified, with the client's id); the invoice stays Due. `admin_verify` sets admin_id and verified_at and marks the invoice Paid. `admin_reject` deletes the PAYMENT. The payment is simulated: no card details exist.

### Feature 13: Client feedback
- **Client:** `/cases/<id>/feedback` · `routes/cases.py`: `feedback` · button Send feedback · only a Done case of their own, once, rating 1 to 5 with a comment
- **Managing Partner:** `/partner/feedback` · `routes/partner.py`: `feedback` · average per attorney with `AVG`, `COUNT`, `GROUP BY`

### Extras: login and passwords
- `routes/auth.py`: `index`, `login`, `logout`. Buttons: Sign in, Sign out.
- `routes/account.py`: `password` (needs the current one, at least 8 characters), `reset` (Admin sets a temporary one and lifts the lock). Buttons: Change password, Set temporary password.

---

## 7. Every button and link

To trace any of them: open the template, find the `url_for(...)`, then open that function.

| Label | Type | Template | Runs |
|---|---|---|---|
| Change password | button | `account/password.html` | `account.password` |
| Set temporary password | button | `account/reset.html` | `account.reset` |
| Save | button | `admin/case_types.html` | `admin.save_case_type` |
| Delete | button | `admin/case_types.html` | `admin.delete_case_type` |
| Add | button | `admin/case_types.html` | `admin.save_case_type` |
| Register client | button | `admin/clients.html` | `admin.clients` |
| Payments | link | `admin/home.html` | `payments.admin_list` |
| Clients | link | `admin/home.html` | `admin.clients` |
| Case types and fees | link | `admin/home.html` | `admin.case_types` |
| Lawyer directory | link | `admin/home.html` | `admin.lawyers` |
| Case dashboard | link | `admin/home.html` | `dashboard.index` |
| Remove | button | `admin/lawyers.html` | `admin.delete_lawyer` |
| Add lawyer | button | `admin/lawyers.html` | `admin.lawyers` |
| Doc reviews | link | `attorney/home.html` | `attorney.reviews` |
| Consultations | link | `attorney/home.html` | `consultations.index` |
| Case dashboard | link | `attorney/home.html` | `dashboard.index` |
| Leave | link | `attorney/home.html` | `attorney.leave` |
| Submit request | button | `attorney/leave.html` | `attorney.leave` |
| Accept this review | button | `attorney/review.html` | `attorney.accept` |
| Submit feedback | button | `attorney/review.html` | `attorney.complete` |
| Download PDF | link | `attorney/review.html` | `attorney.document` |
| Back to doc reviews | link | `attorney/review.html` | `attorney.reviews` |
| Accept | button | `attorney/reviews.html` | `attorney.accept` |
| (shows the title) | link | `attorney/reviews.html` | `attorney.review` |
| Sign out | button | `base.html` | `auth.logout` |
| Case dashboard | link | `base.html` | `dashboard.index` |
| (shows the name) | link | `base.html` | `consultations.index` |
| Assign cases | link | `base.html` | `partner.cases` |
| Feedback | link | `base.html` | `partner.feedback` |
| Leave requests | link | `base.html` | `partner.leave` |
| Case types | link | `base.html` | `admin.case_types` |
| Lawyers | link | `base.html` | `admin.lawyers` |
| Clients | link | `base.html` | `admin.clients` |
| Payments | link | `base.html` | `payments.admin_list` |
| Reset passwords | link | `base.html` | `account.reset` |
| Cases | link | `base.html` | `cases.index` |
| Doc reviews | link | `base.html` | `doc_reviews.index` |
| Invoices due | link | `base.html` | `payments.client_due` |
| Doc reviews | link | `base.html` | `attorney.reviews` |
| Leave | link | `base.html` | `attorney.leave` |
| Change password | link | `base.html` | `account.password` |
| Log in | link | `base.html` | `auth.login` |
| View | link | `base.html` | `consultations.index` |
| (shows the name) | link | `case_documents.html` | `cases.case_document` |
| Send feedback | button | `cases/feedback.html` | `cases.feedback` |
| Register a case | link | `cases/index.html` | `cases.new` |
| Feedback | link | `cases/index.html` | `cases.feedback` |
| Register case | button | `cases/new.html` | `cases.new` |
| Register a case | link | `client/home.html` | `cases.new` |
| My cases | link | `client/home.html` | `cases.index` |
| Submit a document for review | link | `client/home.html` | `doc_reviews.new` |
| My document reviews | link | `client/home.html` | `doc_reviews.index` |
| Invoices due | link | `client/home.html` | `payments.client_due` |
| Cancel booking | button | `consultations/index.html` | `consultations.cancel` |
| Book | button | `consultations/index.html` | `consultations.book` |
| Mark Done | button | `dashboard/index.html` | `attorney.mark_done` |
| Register a case | link | `dashboard/index.html` | `cases.new` |
| Review payments | link | `dashboard/index.html` | `payments.admin_list` |
| Assign pending cases | link | `dashboard/index.html` | `partner.cases` |
| Open doc reviews | link | `dashboard/index.html` | `attorney.reviews` |
| Go to Invoices due to pay | link | `doc_reviews/detail.html` | `payments.client_due` |
| Download PDF | link | `doc_reviews/detail.html` | `doc_reviews.document` |
| Back to my reviews | link | `doc_reviews/detail.html` | `doc_reviews.index` |
| Submit a new document | link | `doc_reviews/index.html` | `doc_reviews.new` |
| (shows the title) | link | `doc_reviews/index.html` | `doc_reviews.detail` |
| Submit for review | button | `doc_reviews/new.html` | `doc_reviews.new` |
| Go to login | link | `error.html` | `auth.login` |
| Sign in | button | `login.html` | `auth.login` |
| Assign | button | `partner/cases.html` | `partner.assign` |
| Decline case | button | `partner/cases.html` | `partner.decline` |
| Reassign | button | `partner/cases.html` | `partner.reassign` |
| Assign pending cases | link | `partner/home.html` | `partner.cases` |
| Leave requests | link | `partner/home.html` | `partner.leave` |
| Client feedback | link | `partner/home.html` | `partner.feedback` |
| Consultations | link | `partner/home.html` | `consultations.index` |
| Case dashboard | link | `partner/home.html` | `dashboard.index` |
| Approve | button | `partner/leave.html` | `partner.decide_leave` |
| Reject | button | `partner/leave.html` | `partner.decide_leave` |
| Verify | button | `payments/admin_list.html` | `payments.admin_verify` |
| Reject | button | `payments/admin_list.html` | `payments.admin_reject` |
| Record offline payment | link | `payments/admin_list.html` | `payments.admin_record` |
| Record verified payment | button | `payments/admin_record.html` | `payments.admin_record` |
| Cancel | link | `payments/admin_record.html` | `payments.admin_list` |
| Pay now | button | `payments/client_due.html` | `payments.pay` |

---

## 8. Every URL and function

Line numbers are for the code as it is now.

### `routes/account.py`

| Function (line) | URL | Method | Who | What it does |
|---|---|---|---|---|
| `password` (14) | `/account/password` | GET, POST | Signed in | Change my own password (needs the current one). |
| `reset` (50) | `/account/reset` | GET, POST | Admin | Admin sets a temporary password for another user who forgot theirs. |

### `routes/admin.py`

| Function (line) | URL | Method | Who | What it does |
|---|---|---|---|---|
| `home` (24) | `/admin/` | GET | Admin | Home page for the Admin role. |
| `parse_money` (29) | (helper) |  |  | A positive amount with at most 2 decimals that fits DECIMAL(10,2), else None. |
| `case_types` (43) | `/admin/case-types` | GET | Admin | List every case type with its fee and how many cases use it. |
| `save_case_type` (63) | `/admin/case-types/save` | POST | Admin | Create a type (no type_id) or change the name and fee of an existing one. |
| `delete_case_type` (104) | `/admin/case-types/<int:type_id>/delete` | POST | Admin | Delete a type, unless any case uses it. |
| `lawyers` (131) | `/admin/lawyers` | GET, POST | Admin | List lawyers (GET) or add one in a single transaction (POST). |
| `delete_lawyer` (247) | `/admin/lawyers/<int:user_id>/delete` | POST | Admin | Remove a lawyer who has no history: child rows first, then LAWYER and USER. |
| `clients` (295) | `/admin/clients` | GET, POST | Admin | List clients (GET) or register one: USER + CLIENT in one transaction (POST). |

### `routes/attorney.py`

| Function (line) | URL | Method | Who | What it does |
|---|---|---|---|---|
| `home` (24) | `/attorney/` | GET | Attorney | Home page for the General Attorney role. |
| `reviews` (31) | `/attorney/reviews` | GET | Attorney | List the paid Pending reviews anyone can accept, and the reviews this attorney took. |
| `review` (69) | `/attorney/reviews/<int:review_id>` | GET | Attorney | Show one review: a paid Pending one (to decide) or one this attorney took. |
| `document` (102) | `/attorney/reviews/<int:review_id>/document` | GET | Attorney | Download the client's PDF. Same visibility rule as the review page. |
| `accept` (129) | `/attorney/reviews/<int:review_id>/accept` | POST | Attorney | Accept a paid Pending review: it becomes In Review and is assigned to this attorney. |
| `complete` (179) | `/attorney/reviews/<int:review_id>/complete` | POST | Attorney | Submit feedback: the review becomes Completed with feedback and completion time. |
| `mark_done` (221) | `/attorney/cases/<int:case_id>/done` | POST | Attorney | Mark one of the logged-in attorney's Ongoing cases as Done. |
| `leave` (252) | `/attorney/leave` | GET, POST | Attorney | Feature 8: apply for leave and see my own requests. |

### `routes/auth.py`

| Function (line) | URL | Method | Who | What it does |
|---|---|---|---|---|
| `index` (18) | `/` | GET | Anyone | Send logged-in users to their home page and everyone else to the login page. |
| `login` (28) | `/login` | GET, POST | Anyone | Show the login form (GET) or check email + password (POST). |
| `logout` (91) | `/logout` | POST | Anyone | End the session. POST only, and protected by the CSRF check. |

### `routes/cases.py`

| Function (line) | URL | Method | Who | What it does |
|---|---|---|---|---|
| `index` (22) | `/cases/` | GET | Client | List the logged-in client's own cases. |
| `new` (52) | `/cases/new` | GET, POST | Client | Show the form (GET) or create the invoice and the case together (POST). |
| `feedback` (134) | `/cases/<int:case_id>/feedback` | GET, POST | Client | Feature 13: the case's own client rates a Done case, once. |
| `visible_documents` (182) | (helper) |  |  | {case_id: [documents]} for the cases this viewer may open (needs a dictionary cursor). |
| `case_document` (206) | `/cases/documents/<int:document_id>` | GET | Signed in | Download one case document (404 unless the viewer may see that case). |

### `routes/client.py`

| Function (line) | URL | Method | Who | What it does |
|---|---|---|---|---|
| `home` (11) | `/client/` | GET | Client | Home page for the Client role. |

### `routes/consultations.py`

| Function (line) | URL | Method | Who | What it does |
|---|---|---|---|---|
| `upcoming_slots` (21) | (helper) |  |  | [(date, 'HH:00:00' start, 'HH:00:00' end)] that have not started yet. |
| `clock` (36) | (helper) |  |  | A TIME value as HH:MM:SS (the MySQL driver returns TIME as a timedelta). |
| `seen_cookie` (44) | (helper) |  |  |  |
| `new_booking_count` (48) | (helper) |  |  | Upcoming bookings a lawyer has not opened yet (shown as the notification). |
| `inject_notification` (70) | (helper) |  |  |  |
| `index` (76) | `/consultations/` | GET | Signed in | The slot list for every General Attorney, and the viewer's own consultations. |
| `book` (156) | `/consultations/book` | POST | Signed in | A client books one listed slot. |
| `cancel` (225) | `/consultations/<int:consultation_id>/cancel` | POST | Signed in | A client cancels their own upcoming consultation; the slot opens again. |

### `routes/dashboard.py`

| Function (line) | URL | Method | Who | What it does |
|---|---|---|---|---|
| `index` (14) | `/dashboard/` | GET | Signed in | Cases with client, attorney, case status and payment status. |

### `routes/doc_reviews.py`

| Function (line) | URL | Method | Who | What it does |
|---|---|---|---|---|
| `index` (23) | `/doc-reviews/` | GET | Client | List the logged-in client's own doc reviews with their invoice status. |
| `new` (50) | `/doc-reviews/new` | GET, POST | Client | Show the upload form (GET) or create invoice + review in one transaction (POST). |
| `detail` (104) | `/doc-reviews/<int:review_id>` | GET | Client | Show one of the logged-in client's reviews (404 for anyone else's). |
| `document` (135) | `/doc-reviews/<int:review_id>/document` | GET | Client | Download the PDF of one of the logged-in client's own reviews (404 for anyone else's). |

### `routes/partner.py`

| Function (line) | URL | Method | Who | What it does |
|---|---|---|---|---|
| `home` (17) | `/partner/` | GET | Partner | Home page for the Managing Partner role. |
| `cover_consultations` (22) | (helper) |  |  | Give each upcoming booking in the leave dates to a free colleague, or remove it. |
| `reassign_case` (69) | (helper) |  |  | Move one Ongoing case to another free General Attorney. True if it moved. |
| `reassign` (92) | `/partner/cases/<int:case_id>/reassign` | POST | Partner | The Managing Partner moves an Ongoing case to another attorney at any time. |
| `decline` (118) | `/partner/cases/<int:case_id>/decline` | POST | Partner | Decline a Pending case with a reason, and settle its invoice. |
| `cases` (164) | `/partner/cases` | GET | Partner | List Pending cases with a dropdown of General Attorneys. |
| `assign` (215) | `/partner/cases/<int:case_id>/assign` | POST | Partner | Assign a Pending case to a General Attorney. |
| `feedback` (256) | `/partner/feedback` | GET | Partner | Feature 13: client feedback per attorney, visible to the Managing Partner only. |
| `leave` (296) | `/partner/leave` | GET | Partner | Feature 9: the Pending leave requests. |
| `decide_leave` (339) | `/partner/leave/<int:leave_id>/decide` | POST | Partner | Feature 9: approve or reject one Pending request. |

### `routes/payments.py`

| Function (line) | URL | Method | Who | What it does |
|---|---|---|---|---|
| `client_due` (46) | `/payments/due` | GET | Client | The logged-in client's own Due invoices (cases and doc reviews) with payment state. |
| `pay` (80) | `/payments/pay/<int:invoice_id>` | POST | Client | Simulated payment: save an unverified PAYMENT for this client, in one transaction. |
| `admin_list` (144) | `/payments/admin` | GET | Admin | Payments awaiting verification, and Due invoices nobody has paid yet. |
| `admin_verify` (195) | `/payments/admin/<int:payment_id>/verify` | POST | Admin | Verify an unverified payment and mark its invoice Paid, in one transaction. |
| `admin_reject` (259) | `/payments/admin/<int:payment_id>/reject` | POST | Admin | Reject an unverified payment: delete it, so the client can pay again. |
| `_form_data` (312) | (helper) |  |  | Load the invoice (with what it is for and any payment) and every client, for the record form. |
| `admin_record` (341) | `/payments/admin/<int:invoice_id>/record` | GET, POST | Admin | Fallback: record an offline payment, already verified (GET shows the form, POST saves). |

---

## 9. SQL ideas, and where to find them

| Idea | Meaning | Example |
|---|---|---|
| `%s` placeholder | Value sent apart from the SQL, stopping injection | every query |
| `JOIN` | Rows matching in both tables | `dashboard.index` |
| `LEFT JOIN` | Keep rows with no match | `admin.case_types`, `auth.login` |
| Derived table + `UNION ALL` | Treat cases and reviews as one list | `payments.client_due` |
| `EXISTS` / `NOT EXISTS` | Does a related row exist? | `partner.assign`, `admin.delete_case_type` |
| `GROUP BY`, `COUNT`, `AVG` | Summaries | `partner.feedback` |
| Scalar subqueries added together | Count all references | `admin.delete_lawyer` |
| Guarded `UPDATE` / `DELETE` | Condition in `WHERE`, then check `rowcount` | `attorney.accept`, `consultations.cancel` |
| `SELECT ... FOR UPDATE` | Lock rows until commit | `consultations.book`, `partner.decide_leave` |
| `commit` / `rollback` | All of the steps, or none | `cases.new` |
| `lastrowid` | ID of the row just inserted | `admin.clients` |

---

## 10. Security

| Threat | Protection | Where |
|---|---|---|
| SQL injection | Placeholders only | all routes |
| Forged form (CSRF) | Token on every POST | `security.py` |
| Script injection (XSS) | Jinja escapes output; strict CSP | templates, `security.py` |
| Stolen passwords | Salted hashes (werkzeug) | `auth`, `account`, `admin` |
| Password guessing | 5 tries, then 15 minutes | `login_limit.py` |
| Opening others' records by changing the ID | Owner is part of the `WHERE` clause | `doc_reviews.detail`, `cases.case_document` |
| Wrong role | Decorators | `access.py` |
| Fake uploads | Name, size and `%PDF-` check | `documents.py` |

---

## 11. Front end

- `base.html` draws the sidebar. Its links change with the role. Each page fills `{% block content %}`.
- `style.css` styles everything using CSS variables; dark mode swaps the variables.
- `app.js`: mobile menu, collapsible sidebar (remembered), current-page highlight, closing messages.
- `theme.js`: applies light or dark before the page paints and runs the toggle.
- No inline CSS or JavaScript, because the Content Security Policy blocks it.

---

## 12. Tests

Run `python -m unittest discover -s tests`. They use a temporary SQLite copy of `schema.sql` and `seed.sql` (`tests/support.py`), so they do not need MySQL and do not touch your data. Still try the app on XAMPP, since SQLite is not MySQL.

---

## 13. Making changes

| To change | Edit |
|---|---|
| Doc review fee | `DOC_REVIEW_FEE` in `config.py` |
| Consultation hours or days | `SLOT_STARTS`, `OFF_DAYS`, `DAYS_SHOWN` in `routes/consultations.py` |
| Login lock | `MAX_FAILURES`, `LOCK_SECONDS` in `login_limit.py` |
| Upload size | `DOC_MAX_BYTES` in `config.py` |
| Decline reasons | `DECLINE_REASONS` in `routes/partner.py` |
| Colours | variables at the top of `static/css/style.css` |
| A new page | add a route function, a template, a link in `base.html` |
| A new column | `schema.sql`, `seed.sql`, the queries, the diagrams |

Practice task: change which days are closed by editing `OFF_DAYS`, run the app, then undo it.

---

## 14. Viva questions

**Why raw SQL and no ORM?** The course requires it, and it shows exactly what runs.

**Is the schema in 3NF?** Yes. Multivalued attributes have their own tables, composite-key tables have no partial dependency, and no non-key column determines another.

**How is inheritance stored?** A table per subtype sharing `user_id` with the parent.

**Why store `amount` in INVOICE when CASE_TYPE has the fee?** It records the price at billing time.

**What stops two clients booking one slot?** `FOR UPDATE` locks the attorney's row; the second request waits, then sees the booking.

**What stops two attorneys accepting one review?** The `UPDATE` only matches while status is Pending; the second changes 0 rows.

**What is a transaction?** Steps that are saved together or not at all, such as invoice plus case.

**Why is `PAYMENT.admin_id` nullable?** The client pays first; an Admin verifies later.

**Why is `client_id` in PAYMENT?** `makes` is 1:N: a client makes many payments and each payment is made by exactly one client, so the foreign key goes on the N side. It is NOT NULL because PAYMENT participates totally.

**Where are PDFs kept?** In the database as LONGBLOB, so file and records save together.

**How are passwords stored?** Only as salted hashes.

**What is CSRF?** Another site submitting a form as you. The session token prevents it.

**What happens to bookings when leave is approved?** They move to a free colleague or are removed, and the partner is told to phone.

**Why can a declined case's invoice be Refunded?** The client had already paid. Returning the money happens outside the app.

Also read `VIVA.md`, which lists the queries.

---

## 15. Known limits

Say these yourself if asked; it shows you understand the system.

- An attorney on approved leave can still accept a doc review, and unfinished reviews stay with them.
- After cases are reassigned, the "On leave" badge does not appear on the partner's case page (it does on Consultations).
- The partner does not see attorneys' expertise when assigning.
- Lawyer and client details cannot be edited, only added (lawyers can be removed).
- Payments and refunds are simulated; there is no email.
- The login lock is forgotten when the app restarts.

---

## 16. Study plan (to Sunday, 3 January)

| Day | Study | Check yourself |
|---|---|---|
| 1 | Sections 1 to 5, `schema.sql` | Draw the 17 tables and links from memory |
| 2 | `app.py`, `access.py`, `security.py`, `auth.py` | Explain one click end to end |
| 3 | Features 1 to 5 | Explain each transaction |
| 4 | Features 6 to 9 | Explain guarded updates and locks |
| 5 | Features 10 to 13 | Write the dashboard query yourself |
| 6 | Demo script in `README.md` | Run it without notes; answer section 14 aloud |

For each of your own 3 features: open the page, press the button, find the route function, read each query, then look at the rows in phpMyAdmin to see what changed.

---

## 17. Transactions, ACID and concurrency

A **transaction** is a group of statements saved together or not at all. The app connects with `autocommit=False`, then calls `commit()` or `rollback()`.

| ACID | In this project |
|---|---|
| Atomicity | Case, invoice and documents are saved together |
| Consistency | Constraints plus Python checks |
| Isolation | REPEATABLE READ with `FOR UPDATE` row locks |
| Durability | InnoDB redo log (full when `innodb_flush_log_at_trx_commit` is 1) |

**Concurrency control:** pessimistic row-level locking (`SELECT ... FOR UPDATE`), guarded `UPDATE`s and `UNIQUE` constraints. The isolation level is InnoDB's default; the code does not set it.

**Example:** two clients book one slot. The first locks the attorney row; the second waits, then sees the booking and is refused.

**Viva line:** "Related statements commit or roll back together, constraints keep the data valid, row locks isolate competing requests, and the redo log makes commits durable."

For theory (isolation levels, anomalies, 2PL, deadlock), see section 15 of `DATABASE_GUIDE.md`.
