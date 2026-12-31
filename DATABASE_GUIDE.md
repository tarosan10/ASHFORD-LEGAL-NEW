# Ashford Legal: Database and MySQL Viva Guide

This is the database companion to `PROJECT_GUIDE.md`. It covers how Flask talks to MySQL, what is in the database, and the SQL you should be able to explain and write.

**Contents:** 1 The connection · 2 Running a query · 3 Fetching to the screen · 4 Saving data · 5 Transactions and locks · 6 Schema and keys · 7 Constraints · 8 EER to tables and normalisation · 9 Queries by feature · 10 SQL basics · 11 Practice queries · 12 phpMyAdmin · 13 Viva questions · 14 Common errors · 15 Transaction theory

---

## 1. How the backend connects to MySQL

```
config.py  (host, port, user, password, database)
    |
db.py      get_connection()  ->  mysql.connector.connect(...)
    |
routes/    conn -> cursor -> execute -> fetch / commit -> close
    |
MySQL (XAMPP)  database: ashford_legal
```

The driver is **mysql-connector-python** (listed in `requirements.txt`). This is the whole of `db.py`:

```python
def get_connection():
    return mysql.connector.connect(
        host=config.DB_HOST,          # localhost
        port=config.DB_PORT,          # 3306
        user=config.DB_USER,          # root
        password=config.DB_PASSWORD,  # empty on a default XAMPP
        database=config.DB_NAME,      # ashford_legal
        charset="utf8mb4",            # full Unicode
        autocommit=False,             # nothing is saved until commit()
        connection_timeout=5,         # give up after 5 seconds
    )
```

`config.py` reads these from **environment variables**, with the defaults shown, so no password is written in the code.

- **Each route opens its own connection and closes it** in a `finally` block, so it is closed even if an error happens.
- There is **no connection pool** and **no ORM**. A pool would reuse connections; it is not needed at this size.
- If MySQL is not running, `connect` raises an error and the user sees the 500 page. The login page itself still opens, because showing it needs no query.

---

## 2. Running a query

```python
conn = get_connection()                  # 1. open
try:
    cur = conn.cursor(dictionary=True)   # 2. cursor: the object that runs SQL
    cur.execute(                         # 3. send SQL and values
        "SELECT title, status FROM `CASE` WHERE client_id = %s",
        (session["user_id"],),
    )
    cases = cur.fetchall()               # 4. read the rows
    cur.close()
finally:
    conn.close()                         # 5. always close
```

| Call | What it does |
|---|---|
| `cur.execute(sql, values)` | Sends one statement; values replace `%s` in order |
| `cur.fetchone()` | Next row, or `None` if there is none |
| `cur.fetchall()` | A list of all remaining rows (empty list if none) |
| `cur.rowcount` | Rows changed by INSERT, UPDATE or DELETE |
| `cur.lastrowid` | The AUTO_INCREMENT id just created |
| `conn.commit()` | Save the changes |
| `conn.rollback()` | Undo everything since the last commit |

**Two kinds of cursor**
- `conn.cursor()` returns tuples: read by position, `row[0]`.
- `conn.cursor(dictionary=True)` returns dictionaries: read by column name, `row["title"]`.

**Why `%s`?** The driver escapes each value, so input is treated as data and never as SQL. If the code glued strings together, an email of `' OR '1'='1` could change the meaning of the query. That attack is **SQL injection**.

`(value,)` needs the comma: it makes a one-item tuple.

`%s` is used for numbers and dates too. It cannot replace a table or column name.

---

## 3. From database to screen

Example: a client opens **My cases**.

1. The browser requests `GET /cases/`.
2. `@client_required` checks the session.
3. `cases.index()` opens a connection and runs:

```sql
SELECT cas.case_id, cas.title, cas.status, cas.decline_reason, cas.filed_date, ctype.type_name,
       inv.amount, inv.status AS payment_status, att_user.name AS attorney_name
FROM `CASE` cas
JOIN CASE_TYPE ctype ON ctype.type_id = cas.type_id
JOIN INVOICE inv ON inv.invoice_id = cas.invoice_id
LEFT JOIN `USER` att_user ON att_user.user_id = cas.attorney_id
WHERE cas.client_id = %s
ORDER BY cas.filed_date DESC, cas.case_id DESC
```

4. `fetchall()` gives a list of dictionaries.
5. `render_template("cases/index.html", cases=cases, ...)` passes the list to the page.
6. The template loops: `{% for c in cases %} {{ c.title }} {% endfor %}`.
7. Flask sends finished HTML. **The browser never talks to MySQL.**

Why this query looks like this:
- `JOIN CASE_TYPE` and `INVOICE`: every case has both, so an inner join loses nothing.
- `LEFT JOIN USER`: a Pending case has no attorney. An inner join would hide it.
- `WHERE cas.client_id = %s`: the id comes from the session, so a client cannot ask for someone else's cases.
- `AS payment_status`: both CASE and INVOICE have `status`, so one is renamed.

---

## 4. From form to database

Example: a client registers a case (`cases.new`).

```
form  ->  request.form["title"]  ->  validate  ->  INSERT INVOICE  ->  lastrowid
      ->  INSERT CASE (with that invoice_id)  ->  INSERT CASE_DOCUMENT  ->  commit
```

- The browser's values arrive in `request.form` and files in `request.files`.
- The server validates them again, because browser checks can be skipped.
- The **fee is read from CASE_TYPE**, not from the form, so it cannot be tampered with.
- `lastrowid` of the invoice becomes `CASE.invoice_id`.
- One `commit()` saves all of it. An error before that leads to `rollback()`.

---

## 5. Transactions and locks

A **transaction** is a group of statements that all succeed or all fail. **ACID:** Atomic (all or nothing), Consistent (rules still hold), Isolated (others do not see half-done work), Durable (committed data survives a crash).

`autocommit=False`, so the first statement starts a transaction and `commit()` ends it. `ENGINE = InnoDB` on every table is what provides transactions, row locks and foreign keys.

| Transaction | Statements saved together |
|---|---|
| Add lawyer | USER, LAWYER, subtype, LAWYER_EXPERTISE |
| Register client | USER, CLIENT |
| Register case | INVOICE, CASE, CASE_DOCUMENT |
| Submit document | INVOICE, DOC_REVIEW |
| Client pays | PAYMENT |
| Verify payment | PAYMENT, INVOICE |
| Decline case | CASE, INVOICE |
| Apply for leave | LEAVE_REQUEST, LEAVE_REASONS |
| Approve leave | CONSULTATION, CASE, LEAVE_REQUEST |

### `SELECT ... FOR UPDATE`
It locks the rows it reads until commit or rollback. Another transaction wanting the same rows waits.

```sql
SELECT user_id FROM GENERAL_ATTORNEY WHERE user_id = %s FOR UPDATE
```

Without it, two clients could both see a slot as free and both book it. With it, the second waits, then finds the first booking.

### Guarded UPDATE
Put the condition inside the statement, then check `rowcount`:

```sql
UPDATE DOC_REVIEW SET status = 'In Review', attorney_id = %s
WHERE review_id = %s AND status = 'Pending'
  AND invoice_id IN (SELECT invoice_id FROM INVOICE WHERE status = 'Paid')
```

If `rowcount` is 0, someone else got there first. Checking and changing happen in one step.

---

## 6. Schema and keys

17 tables and 1 view. PK = primary key, FK = foreign key.

| Table | PK | Other columns | FKs point to |
|---|---|---|---|
| USER | user_id | name, email (unique), password_hash | |
| ADMIN | user_id | office_extension | USER |
| CLIENT | user_id | company_name, company_address, contact_phone | USER |
| LAWYER | user_id | monthly_salary, registration_number (unique) | USER |
| LAWYER_EXPERTISE | (user_id, field_of_expertise) | | LAWYER |
| GENERAL_ATTORNEY | user_id | desk_number (unique) | LAWYER |
| MANAGING_PARTNER | user_id | appointed_date | LAWYER |
| CASE_TYPE | type_id | type_name (unique), fee | |
| INVOICE | invoice_id | amount, status, issued_date | |
| CONSULTATION | consultation_id | consult_date, start_time, end_time | client_id: CLIENT, lawyer_id: LAWYER |
| DOC_REVIEW | review_id | title, document_name, document_data, status, submitted_at, feedback, completed_at | client_id: CLIENT, attorney_id: GENERAL_ATTORNEY, invoice_id: INVOICE |
| CASE | case_id | title, description, status, decline_reason, filed_date, assigned_date | client_id, attorney_id, partner_id, type_id, invoice_id |
| CASE_DOCUMENT | document_id | document_name, document_data | case_id: CASE |
| FEEDBACK | feedback_id | rating, comment, given_at | case_id: CASE |
| PAYMENT | payment_id | amount, paid_at, method, verified_at | invoice_id: INVOICE, admin_id: ADMIN, client_id: CLIENT |
| LEAVE_REQUEST | leave_id | start_date, end_date, status, rejection_reason | attorney_id: GENERAL_ATTORNEY, partner_id: MANAGING_PARTNER |
| LEAVE_REASONS | (leave_id, reason) | | LEAVE_REQUEST |

**Key words**
- **Primary key:** identifies a row; unique and never NULL.
- **Foreign key:** must match a primary key in another table, or be NULL if allowed.
- **Composite key:** a primary key of more than one column.
- **Candidate key:** any column set that could be the key. `USER.email` and `LAWYER.registration_number` are examples.
- **AUTO_INCREMENT:** MySQL picks the next number.

---

## 7. Constraints

| Constraint | Example here |
|---|---|
| NOT NULL | every USER column |
| UNIQUE | email, type_name, one invoice per case |
| DEFAULT | `status ... DEFAULT 'Pending'` |
| ENUM | `status ENUM('Due','Paid','Cancelled','Refunded')` |
| CHECK | `rating BETWEEN 1 AND 5`, `fee > 0`, `end_time > start_time` |
| FOREIGN KEY | `fk_case_client` |

A CHECK can tie columns together. `chk_case_assignment` says a Pending case has no attorney, partner or assigned date, and an Ongoing or Done case has all three.

**No ON DELETE clause** is written, so the default **RESTRICT** applies: a referenced row cannot be deleted. That is why `delete_lawyer` removes child rows first.

**Data types:** `DECIMAL(10,2)` for money (FLOAT has rounding errors); `VARCHAR(n)` for short text; `TEXT` for long text; `DATE`, `TIME`, `DATETIME`; `LONGBLOB` for the PDF bytes.

**Index:** speeds up searching. Primary, unique and foreign keys are indexed automatically. One extra index, `idx_consultation_lawyer_slot`, speeds the booking overlap check.

**Rules the app must keep** (the schema cannot): each user is in exactly one subclass table, and each lawyer in exactly one of the two lawyer tables; an invoice belongs to a case or a review, not both; no overlapping bookings. The top of `schema.sql` lists them.

---

### The USER_ROLE view (mapping option 8A)

No table stores a user's type. The subclass table that holds the `user_id` says what the user is, and this view reads it from there. A view is a saved query: it stores no data, so it can never disagree with the tables.

```sql
CREATE VIEW USER_ROLE AS
SELECT user_id, 'admin' AS role, NULL AS lawyer_type FROM ADMIN
UNION ALL SELECT user_id, 'client', NULL FROM CLIENT
UNION ALL SELECT user_id, 'lawyer', 'General Attorney' FROM GENERAL_ATTORNEY
UNION ALL SELECT user_id, 'lawyer', 'Managing Partner' FROM MANAGING_PARTNER;
```

`UNION ALL` stacks the four results into one list. The app uses the view at login (`auth.login`), to check a logged-in account (`access.drop_removed_account`) and for the lawyer list (`admin.lawyers`).

**Viva line:** "We used option 8A, so we do not store a type column. A view derives the type from the subclass tables."

## 8. EER to tables, and normalisation

| EER idea | How it was mapped | Here |
|---|---|---|
| Entity | a table | CASE, INVOICE |
| Multivalued attribute | its own table | LAWYER_EXPERTISE, LEAVE_REASONS |
| 1:N relationship | FK on the N side | CASE.client_id |
| 1:1 relationship | FK with UNIQUE | CASE.invoice_id |
| 1:N relationship | a foreign key on the N side | PAYMENT.client_id (`makes`) |
| M:N relationship | a junction table | none in this design |
| Specialisation (disjoint, total) | a table per subclass sharing the PK | USER, LAWYER subtypes |

**Disjoint:** a user is only one of admin, client, lawyer. **Total:** every user is one of them.

**Normal forms**
- **1NF:** one value per cell. Expertise is in its own table, not a comma list.
- **2NF:** no column depends on only part of a composite key. The composite-key tables have no non-key columns.
- **3NF:** no non-key column depends on another non-key column. A case stores `type_id`, not the type name and fee.

`INVOICE.amount` is not a 3NF violation: it is the price **at billing time**, and it must not change when the fee changes. `PAYMENT.amount` is likewise a record of what was paid.

---

## 9. The queries by feature

`VIVA.md` lists every query. These are the ones worth knowing well.

| Feature | Function | SQL to explain |
|---|---|---|
| Login | `auth.login` | LEFT JOIN the USER_ROLE view to get the role |
| 1 Case types | `admin.case_types` | LEFT JOIN, COUNT, GROUP BY |
| 1 Delete type | `admin.delete_case_type` | DELETE with NOT EXISTS |
| 2 Lawyers | `admin.lawyers` | four INSERTs, two LEFT JOINs |
| 3 Clients | `admin.clients` | supertype then subtype INSERT |
| 4 Register case | `cases.new` | lastrowid chain |
| 5 Assign | `partner.assign` | UPDATE with EXISTS and NOT EXISTS |
| 6 Submit document | `doc_reviews.new` | INSERT with LONGBLOB |
| 7 Accept | `attorney.accept` | guarded UPDATE with subquery |
| 8 Leave | `attorney.leave` | date overlap test |
| 9 Decide leave | `partner.decide_leave` | FOR UPDATE, several tables |
| 10 Dashboard | `dashboard.index` | five-table join, role filter |
| 11 Booking | `consultations.book` | time overlap test |
| 12 Payments | `payments.client_due` | UNION ALL derived table |
| 13 Feedback | `partner.feedback` | AVG, COUNT, GROUP BY |

**Overlap test** (booking and leave): two ranges overlap when each starts before the other ends.

```sql
start_time < %s   -- the new end
AND end_time > %s -- the new start
```

Leave uses `<=` and `>=` because both end days count.

---

## 10. SQL basics they may ask

| Group | Commands |
|---|---|
| DDL (structure) | CREATE, ALTER, DROP, TRUNCATE |
| DML (data) | SELECT, INSERT, UPDATE, DELETE |
| TCL (transactions) | COMMIT, ROLLBACK |

- **Order of writing:** SELECT, FROM, JOIN, WHERE, GROUP BY, HAVING, ORDER BY, LIMIT.
- **Order of running:** FROM/JOIN, WHERE, GROUP BY, HAVING, SELECT, ORDER BY, LIMIT.
- **WHERE vs HAVING:** WHERE filters rows before grouping; HAVING filters groups.
- **INNER vs LEFT JOIN:** inner keeps matches only; left keeps every row of the first table.
- **DELETE vs TRUNCATE vs DROP:** chosen rows; all rows; the whole table.
- **UNION vs UNION ALL:** UNION removes duplicates; UNION ALL keeps them and is faster.
- **COUNT(*) vs COUNT(col):** all rows; only rows where the column is not NULL.
- **NULL:** test with `IS NULL`, never `= NULL`.
- **Views, triggers, stored procedures:** this project uses none. The rules are CHECK constraints and Python code.

---

## 11. Practice queries

Run these in phpMyAdmin on freshly loaded demo data. Cover the SQL, write it yourself, then compare. The results below are from the demo data.

### 1. All cases with client company and attorney, keeping unassigned ones

```sql
SELECT cas.case_id, cli.company_name, att_user.name AS attorney
FROM `CASE` cas
JOIN CLIENT cli ON cli.user_id = cas.client_id
LEFT JOIN `USER` att_user ON att_user.user_id = cas.attorney_id
ORDER BY cas.case_id;
```

| case_id | company_name | attorney |
|---|---|---|
| 1 | Gillis Industries | NULL |
| 2 | Gillis Industries | Mike Ross |
| 3 | Forstman Capital | NULL |
| 4 | Forstman Capital | Rachel Zane |
| 5 | Forstman Capital | Rachel Zane |

### 2. Number of cases of each type, including types with none

```sql
SELECT ctype.type_name, COUNT(cas.case_id) AS case_count
FROM CASE_TYPE ctype
LEFT JOIN `CASE` cas ON cas.type_id = ctype.type_id
GROUP BY ctype.type_id, ctype.type_name
ORDER BY ctype.type_name;
```

| type_name | cases |
|---|---|
| Corporate | 3 |
| Criminal Defense | 1 |
| Family Law | 0 |
| Intellectual Property | 1 |

### 3. Total verified money received

```sql
SELECT SUM(amount) AS received
FROM PAYMENT
WHERE admin_id IS NOT NULL;
```

| received |
|---|
| 3650.00 |

### 4. Lawyers with more than one field of expertise

```sql
SELECT usr.name, COUNT(*) AS fields
FROM LAWYER_EXPERTISE expertise
JOIN `USER` usr ON usr.user_id = expertise.user_id
GROUP BY expertise.user_id, usr.name
HAVING COUNT(*) > 1
ORDER BY usr.name;
```

| name | fields |
|---|---|
| Harvey Specter | 2 |
| Mike Ross | 2 |

### 5. Lawyers paid more than the average

```sql
SELECT law_user.name, law.monthly_salary
FROM LAWYER law
JOIN `USER` law_user ON law_user.user_id = law.user_id
WHERE law.monthly_salary > (SELECT AVG(monthly_salary) FROM LAWYER);
```

| name | monthly_salary |
|---|---|
| Harvey Specter | 9500.00 |

### 6. Clients who have never booked a consultation

```sql
SELECT cli.company_name
FROM CLIENT cli
WHERE NOT EXISTS (SELECT 1 FROM CONSULTATION cons WHERE cons.client_id = cli.user_id);
```

| company_name |
|---|
| McKernen Motors |

### 7. Ongoing cases per general attorney, with registration number

```sql
SELECT att_user.name, law.registration_number, COUNT(cas.case_id) AS ongoing
FROM GENERAL_ATTORNEY gatt
JOIN LAWYER law ON law.user_id = gatt.user_id
JOIN `USER` att_user ON att_user.user_id = gatt.user_id
LEFT JOIN `CASE` cas ON cas.attorney_id = gatt.user_id AND cas.status = 'Ongoing'
GROUP BY gatt.user_id, att_user.name, law.registration_number
ORDER BY att_user.name;
```

| name | registration_number | ongoing |
|---|---|---|
| Mike Ross | REG-1001 | 1 |
| Rachel Zane | REG-1002 | 1 |

---

## 12. Looking at the database in XAMPP

1. Start MySQL (and Apache, for phpMyAdmin) in the XAMPP Control Panel.
2. Open `http://localhost/phpmyadmin` and click `ashford_legal`.
3. **Structure** shows columns and keys; **SQL** runs a query; **Designer** draws the links.

Useful commands:

```sql
SHOW TABLES;
DESCRIBE `CASE`;
SHOW CREATE TABLE `CASE`;   -- every constraint
EXPLAIN SELECT * FROM CONSULTATION WHERE lawyer_id = 4;   -- which index is used
```

Good demo habit: press a button in the app, then refresh the table and point at the new row.

`sql/schema.sql` **drops and recreates** the database. `sql/seed.sql` loads demo rows. After any schema change, run both again, in that order.

---

## 13. Viva questions

**How does your project connect to MySQL?** `db.get_connection()` calls `mysql.connector.connect` with settings from `config.py`.

**What is a cursor?** The object that sends SQL and holds the result rows.

**fetchone or fetchall?** One row or `None`; or a list of all rows.

**Why autocommit off?** So related statements are saved together.

**What if you forget commit()?** The changes are discarded when the connection closes.

**What does rollback() after commit() do?** Nothing. It only undoes uncommitted work.

**How do you stop SQL injection?** Values go through `%s` placeholders.

**How do you know an UPDATE worked?** `cur.rowcount`.

**How do you get the id of a new row?** `cur.lastrowid`.

**Where does the data go after fetching?** Into `render_template`, where Jinja loops over it.

**Where is inheritance?** USER to ADMIN, CLIENT, LAWYER; LAWYER to two subtypes.

**Why are USER and CASE in backticks?** They clash with MySQL words. `comment` is quoted for the same reason.

**Why DECIMAL for money?** It is exact.

**What happens if you delete a case type in use?** The query's NOT EXISTS matches nothing; the foreign key would also block it.

**What isolation level is used?** The InnoDB default, REPEATABLE READ. Rows that must not change are locked with FOR UPDATE.

**What is a derived table?** A subquery in FROM, given an alias, such as `x` in `payments.client_due`.

**Why store PDFs in the database?** The file and its records are saved in one transaction. The cost is a bigger database.

---

## 14. Common errors

| Error | Likely cause |
|---|---|
| Can't connect to MySQL server | MySQL not started in XAMPP |
| Access denied for user | wrong DB_USER or DB_PASSWORD |
| Unknown database | `schema.sql` not run |
| Unknown column (database is older than the code) | run `schema.sql`, then `seed.sql` |
| Packet bigger than max_allowed_packet | set `max_allowed_packet=64M` in `my.ini` |
| Duplicate entry | a UNIQUE or primary key already has that value |
| Cannot delete or update a parent row | a foreign key still refers to it |
| Unread result found | fetch all rows before running the next query |

---

## 15. Transaction theory with project examples

### ACID

| Property | Meaning | In this project |
|---|---|---|
| Atomicity | All statements happen, or none | `autocommit=False`, one `commit()`, `rollback()` on failure (`cases.new`) |
| Consistency | Every commit leaves the data valid | PK, FK, UNIQUE, CHECK, plus Python checks |
| Isolation | Running transactions do not interfere | REPEATABLE READ, `FOR UPDATE`, guarded `UPDATE` |
| Durability | Committed data survives a crash | InnoDB redo log |

Some rules, such as no overlapping bookings, are enforced by Python inside a transaction, not by the database. Full durability needs `innodb_flush_log_at_trx_commit = 1`:

```sql
SHOW VARIABLES LIKE 'innodb_flush_log_at_trx_commit';
```

### Transaction states
Active (running statements), Partially committed (last statement done), Committed (saved), Failed (an error), Aborted (rolled back).

### Isolation level
**REPEATABLE READ**, the InnoDB default. The code does not set one, so a changed server setting would apply. Check it:

```sql
SELECT @@tx_isolation;          -- MariaDB (XAMPP)
-- SELECT @@transaction_isolation;   -- MySQL 8
```

| Level | Dirty read | Non-repeatable read | Phantom read |
|---|---|---|---|
| READ UNCOMMITTED | possible | possible | possible |
| READ COMMITTED | prevented | possible | possible |
| REPEATABLE READ | prevented | prevented | possible in the standard; InnoDB largely prevents it |
| SERIALIZABLE | prevented | prevented | prevented |

- **Dirty read:** reading data another transaction has not committed.
- **Non-repeatable read:** the same row reads differently the second time.
- **Phantom read:** the same query returns new rows the second time.
- **Lost update:** two writers overwrite each other.

### Concurrency control
The project uses **pessimistic, row-level locking**.

| Technique | What it does | Where |
|---|---|---|
| `SELECT ... FOR UPDATE` | Exclusive lock until commit or rollback | `consultations.book`, `payments.pay`, `partner.decide_leave`, `partner.assign` |
| Guarded `UPDATE` | Changes the row only in the expected state | `attorney.accept`, `partner.assign` |
| `UNIQUE` | Rejects duplicates as a last defence | one payment per invoice, one feedback per case |

- **Shared lock:** others may also read-lock. **Exclusive lock:** no one else may lock or change the row.
- **Two-phase locking (2PL):** a growing phase takes locks, a shrinking phase releases them. InnoDB holds both shared and exclusive locks until commit (rigorous 2PL).
- **MVCC:** ordinary `SELECT`s read a snapshot and take no locks.
- **Deadlock:** two transactions each wait for the other. InnoDB detects it and rolls one back. This app does not retry. It avoids the one clash it had (verifying a payment while declining its case) by always locking the invoice before the payment. A consistent lock order is the usual way to prevent deadlock.
- **Serializable schedule:** its result equals running the transactions one after another.

### A schedule to explain
Two clients book the same attorney and time.

| Step | Client A | Client B |
|---|---|---|
| 1 | locks the attorney row | |
| 2 | | asks for the same lock and waits |
| 3 | finds the slot free, inserts, commits | |
| 4 | | gets the lock, finds the booking, is refused |

### Likely questions
**Which concurrency control did you use?** Row-level locking with `FOR UPDATE`, under REPEATABLE READ.

**Why not SERIALIZABLE?** It locks more and slows users down; locking the few contested rows is enough here.

**What if the server crashes in the middle of a transaction?** On restart InnoDB undoes uncommitted changes and keeps committed ones.

**Do you use savepoints?** No. Each transaction is committed or rolled back as a whole.
