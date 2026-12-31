# Ashford Legal SQL notes

`%s` is a placeholder sent separately from the SQL, which prevents SQL injection.

## Key ideas

- Transaction: several statements are saved together (`commit`) or not at all (`rollback`).
- Guarded UPDATE or DELETE: the condition is in `WHERE`, and `rowcount` shows whether it applied.
- `FOR UPDATE`: locks a row so a second request waits (bookings, leave approval, reassignment).
- `JOIN` keeps matching rows; `LEFT JOIN` also keeps rows with no match (a case with no attorney).
- `EXISTS` / `NOT EXISTS`: a subquery that tests whether a related row is there.
- `GROUP BY` with `COUNT` / `AVG`: one result row per group.

## Features 1, 2, 3 (Admin)
File: `routes/admin.py`

### `case_types`
List every case type with its fee and how many cases use it.

LEFT JOIN keeps types with no cases; COUNT(cas.case_id) is then 0.

```sql
SELECT ctype.type_id, ctype.type_name, ctype.fee, COUNT(cas.case_id) AS case_count FROM CASE_TYPE ctype LEFT JOIN `CASE` cas ON cas.type_id = ctype.type_id GROUP BY ctype.type_id, ctype.type_name, ctype.fee ORDER BY ctype.type_name
```

### `save_case_type`
Create a type (no type_id) or change the name and fee of an existing one.

Is the name taken by a different type? (type_name is also UNIQUE.)

```sql
SELECT type_id FROM CASE_TYPE WHERE LOWER(type_name) = LOWER(%s) AND type_id <> %s
```

Only CASE_TYPE changes. INVOICE.amount is its own copy, so old bills stay.

```sql
UPDATE CASE_TYPE SET type_name = %s, fee = %s WHERE type_id = %s
```

A new case type.

```sql
INSERT INTO CASE_TYPE (type_name, fee) VALUES (%s, %s)
```

### `delete_case_type`
Delete a type, unless any case uses it.

Delete only when no case points at this type (one guarded statement).

```sql
DELETE FROM CASE_TYPE WHERE type_id = %s AND NOT EXISTS (SELECT 1 FROM `CASE` WHERE type_id = %s)
```

### `lawyers`
List lawyers (GET) or add one in a single transaction (POST).

Is the email already used by any user? (email is also UNIQUE.)

```sql
SELECT user_id FROM `USER` WHERE email = %s
```

Step 1: the USER row (supertype), storing only the password hash.

```sql
INSERT INTO `USER` (name, email, password_hash) VALUES (%s, %s, %s)
```

Step 2: the LAWYER row, sharing the same user_id.

```sql
INSERT INTO LAWYER (user_id, monthly_salary, registration_number) VALUES (%s, %s, %s)
```

Step 3: the one subtype table for the chosen type.

```sql
INSERT INTO GENERAL_ATTORNEY (user_id, desk_number) VALUES (%s, %s)
-- or INSERT INTO MANAGING_PARTNER (user_id, appointed_date) VALUES (%s, CURDATE())
```

Step 4: one row per field of expertise.

```sql
INSERT INTO LAWYER_EXPERTISE (user_id, field_of_expertise) VALUES (%s, %s)
```

Every lawyer with name, email, type and salary (this page is Admin only).

```sql
SELECT law.user_id, law_user.name, law_user.email, urole.lawyer_type, law.monthly_salary, law.registration_number, gatt.desk_number, mpart.appointed_date FROM LAWYER law JOIN `USER` law_user ON law_user.user_id = law.user_id JOIN USER_ROLE urole ON urole.user_id = law.user_id AND urole.role = 'lawyer' LEFT JOIN GENERAL_ATTORNEY gatt ON gatt.user_id = law.user_id LEFT JOIN MANAGING_PARTNER mpart ON mpart.user_id = law.user_id ORDER BY law_user.name
```

All expertise rows, grouped per lawyer below.

```sql
SELECT user_id, field_of_expertise FROM LAWYER_EXPERTISE ORDER BY field_of_expertise
```

### `delete_lawyer`
Remove a lawyer who has no history: child rows first, then LAWYER and USER.

Lock the lawyer row so nothing new can reference it while we check.

```sql
SELECT user_id FROM LAWYER WHERE user_id = %s FOR UPDATE
```

Count every row that refers to this lawyer.

```sql
SELECT (SELECT COUNT(*) FROM `CASE` WHERE attorney_id = %s OR partner_id = %s) + (SELECT COUNT(*) FROM DOC_REVIEW WHERE attorney_id = %s) + (SELECT COUNT(*) FROM CONSULTATION WHERE lawyer_id = %s) + (SELECT COUNT(*) FROM LEAVE_REQUEST WHERE attorney_id = %s OR partner_id = %s)
```

Child rows first, then parents, because of the foreign keys.

```sql
DELETE FROM LAWYER_EXPERTISE WHERE user_id = %s
```

Subtype row: the lawyer is in only one of these two tables.

```sql
DELETE FROM GENERAL_ATTORNEY WHERE user_id = %s
```

The other subtype table (deletes 0 rows if not there).

```sql
DELETE FROM MANAGING_PARTNER WHERE user_id = %s
```

The LAWYER row.

```sql
DELETE FROM LAWYER WHERE user_id = %s
```

Finally the USER row.

```sql
DELETE FROM `USER` WHERE user_id = %s
```

### `clients`
List clients (GET) or register one: USER + CLIENT in one transaction (POST).

Is the email already used by any user? (email is also UNIQUE.)

```sql
SELECT user_id FROM `USER` WHERE email = %s
```

Step 1: the USER row, storing only the password hash.

```sql
INSERT INTO `USER` (name, email, password_hash) VALUES (%s, %s, %s)
```

Step 2: the CLIENT row (subtype), sharing the same user_id.

```sql
INSERT INTO CLIENT (user_id, company_name, company_address, contact_phone) VALUES (%s, %s, %s, %s)
```

Every client with their login details and company (no password hash).

```sql
SELECT cli_user.name, cli_user.email, cli.company_name, cli.company_address, cli.contact_phone FROM CLIENT cli JOIN `USER` cli_user ON cli_user.user_id = cli.user_id ORDER BY cli.company_name
```

## Features 4 and 13, case documents
File: `routes/cases.py`

### `index`
List the logged-in client's own cases.

Only this client's cases. JOIN gives the type name and the invoice; LEFT JOIN keeps Pending cases, which have no attorney yet.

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

### `new`
Show the form (GET) or create the invoice and the case together (POST).

All case types with their fixed fee, for the dropdown.

```sql
SELECT type_id, type_name, fee FROM CASE_TYPE ORDER BY type_name
```

Read the fee of the chosen type from the database (never from the form).

```sql
SELECT fee FROM CASE_TYPE WHERE type_id = %s
```

Step 1: the invoice, with a snapshot of today's fee.

```sql
INSERT INTO INVOICE (amount, status, issued_date) VALUES (%s, 'Due', CURDATE())
```

Step 2: the case, Pending, owned by the logged-in client and linked to that invoice. attorney_id, partner_id and assigned_date are left NULL.

```sql
INSERT INTO `CASE` (title, description, status, filed_date, client_id, type_id, invoice_id) VALUES (%s, %s, 'Pending', CURDATE(), %s, %s, %s)
```

Step 3: one row per attached PDF, in the same transaction.

```sql
INSERT INTO CASE_DOCUMENT (case_id, document_name, document_data) VALUES (%s, %s, %s)
```

### `feedback`
Feature 13: the case's own client rates a Done case, once.

The client's own case only. FOR UPDATE locks it, so two submissions at the same moment wait for each other and the second one sees the first.

```sql
SELECT case_id, title, status FROM `CASE` WHERE case_id = %s AND client_id = %s FOR UPDATE
```

Has this case already been rated? (FEEDBACK.case_id is also UNIQUE.)

```sql
SELECT rating, `comment` FROM FEEDBACK WHERE case_id = %s
```

Save the feedback; the attorney is found later through CASE.attorney_id.

```sql
INSERT INTO FEEDBACK (rating, `comment`, given_at, case_id) VALUES (%s, %s, NOW(), %s)
```

### `visible_documents`
{case_id: [documents]} for the cases this viewer may open (needs a dictionary cursor).

Names only, never the file data. A client gets their own cases, a General Attorney the cases assigned to them, the Managing Partner all. Admin gets none.

```sql
SELECT cdoc.document_id, cdoc.case_id, cdoc.document_name
FROM CASE_DOCUMENT cdoc
JOIN `CASE` cas ON cas.case_id = cdoc.case_id
WHERE %s = 'Managing Partner'
   OR (%s = 'client' AND cas.client_id = %s)
   OR (%s = 'General Attorney' AND cas.attorney_id = %s)
ORDER BY cdoc.document_id
```

### `case_document`
Download one case document (404 unless the viewer may see that case).

The same visibility rule is part of the WHERE clause, so changing the ID in the URL cannot open someone else's file.

```sql
SELECT cdoc.document_name, cdoc.document_data
FROM CASE_DOCUMENT cdoc
JOIN `CASE` cas ON cas.case_id = cdoc.case_id
WHERE cdoc.document_id = %s
  AND (%s = 'Managing Partner'
       OR (%s = 'client' AND cas.client_id = %s)
       OR (%s = 'General Attorney' AND cas.attorney_id = %s))
```

## Features 5, 9, reassignment and feedback view
File: `routes/partner.py`

### `cover_consultations`
Give each upcoming booking in the leave dates to a free colleague, or remove it.

Bookings of this attorney inside the leave that have not started yet.

```sql
SELECT cons.consultation_id, cons.consult_date, cons.start_time, cons.end_time, cons.client_id, cli.company_name, cli.contact_phone FROM CONSULTATION cons JOIN CLIENT cli ON cli.user_id = cons.client_id WHERE cons.lawyer_id = %s AND cons.consult_date BETWEEN %s AND %s AND (cons.consult_date > %s OR (cons.consult_date = %s AND cons.start_time > %s)) FOR UPDATE
```

One General Attorney who is not on leave that day and not booked at that time.

```sql
SELECT gatt.user_id, att_user.name FROM GENERAL_ATTORNEY gatt JOIN `USER` att_user ON att_user.user_id = gatt.user_id WHERE gatt.user_id <> %s AND NOT EXISTS (SELECT 1 FROM LEAVE_REQUEST lreq WHERE lreq.attorney_id = gatt.user_id AND lreq.status = 'Approved' AND %s BETWEEN lreq.start_date AND lreq.end_date) AND NOT EXISTS (SELECT 1 FROM CONSULTATION cons WHERE cons.lawyer_id = gatt.user_id AND cons.consult_date = %s AND cons.start_time < %s AND cons.end_time > %s) ORDER BY gatt.user_id LIMIT 1 FOR UPDATE
```

Remove the old booking.

```sql
DELETE FROM CONSULTATION WHERE consultation_id = %s
```

Same time with the colleague; the new ID makes it show as a new booking for them.

```sql
INSERT INTO CONSULTATION (consult_date, start_time, end_time, client_id, lawyer_id) VALUES (%s, %s, %s, %s, %s)
```

### `reassign_case`
Move one Ongoing case to another free General Attorney. True if it moved.

Lock the new attorney so their leave cannot be approved in the middle of this.

```sql
SELECT user_id FROM GENERAL_ATTORNEY WHERE user_id = %s FOR UPDATE
```

Guarded UPDATE: the case must be Ongoing, the attorney must be a different one and must have no approved leave that is current or coming up.

```sql
UPDATE `CASE`
SET attorney_id = %s, partner_id = %s, assigned_date = CURDATE()
WHERE case_id = %s AND status = 'Ongoing' AND attorney_id <> %s
  AND EXISTS (SELECT 1 FROM GENERAL_ATTORNEY WHERE user_id = %s)
  AND NOT EXISTS (SELECT 1 FROM LEAVE_REQUEST WHERE attorney_id = %s
                  AND status = 'Approved' AND end_date >= CURDATE())
```

### `decline`
Decline a Pending case with a reason, and settle its invoice.

Lock the case and its invoice so no payment can change in the middle.

```sql
SELECT inv.invoice_id, inv.status FROM `CASE` cas JOIN INVOICE inv ON inv.invoice_id = cas.invoice_id WHERE cas.case_id = %s AND cas.status = 'Pending' FOR UPDATE
```

Is there a payment the Admin has not checked yet?

```sql
SELECT payment_id FROM PAYMENT WHERE invoice_id = %s AND admin_id IS NULL FOR UPDATE
```

Decline: record who declined and why. No attorney is assigned.

```sql
UPDATE `CASE` SET status = 'Declined', partner_id = %s, decline_reason = %s WHERE case_id = %s AND status = 'Pending'
```



```sql
UPDATE INVOICE SET status = %s WHERE invoice_id = %s
```

### `cases`
List Pending cases with a dropdown of General Attorneys.

Pending cases, oldest first, with client company, type and payment status.

```sql
SELECT cas.case_id, cas.title, cas.description, cas.filed_date, cli.company_name,
       ctype.type_name, inv.status AS payment_status
FROM `CASE` cas
JOIN CLIENT cli ON cli.user_id = cas.client_id
JOIN CASE_TYPE ctype ON ctype.type_id = cas.type_id
JOIN INVOICE inv ON inv.invoice_id = cas.invoice_id
WHERE cas.status = 'Pending'
ORDER BY cas.filed_date, cas.case_id
```

Every General Attorney (the name comes from USER).

```sql
SELECT gatt.user_id, att_user.name FROM GENERAL_ATTORNEY gatt JOIN `USER` att_user ON att_user.user_id = gatt.user_id ORDER BY att_user.name
```

Approved leave that has not ended yet, shown next to each name.

```sql
SELECT attorney_id, start_date, end_date FROM LEAVE_REQUEST WHERE status = 'Approved' AND end_date >= CURDATE() ORDER BY start_date DESC
```

Ongoing cases with their current attorney, for reassignment.

```sql
SELECT cas.case_id, cas.title, cas.attorney_id, att_user.name AS attorney_name FROM `CASE` cas JOIN `USER` att_user ON att_user.user_id = cas.attorney_id WHERE cas.status = 'Ongoing' ORDER BY cas.case_id
```

### `assign`
Assign a Pending case to a General Attorney.

Lock the attorney so their leave cannot be approved in the middle of this.

```sql
SELECT user_id FROM GENERAL_ATTORNEY WHERE user_id = %s FOR UPDATE
```

One guarded UPDATE: all four columns change together (the CHECK on CASE requires it). It matches only a Pending case and a real General Attorney, so a second assignment changes 0 rows. Payment status is not checked.

```sql
UPDATE `CASE`
SET attorney_id = %s, partner_id = %s, assigned_date = CURDATE(), status = 'Ongoing'
WHERE case_id = %s AND status = 'Pending'
  AND EXISTS (SELECT 1 FROM GENERAL_ATTORNEY WHERE user_id = %s)
  AND NOT EXISTS (SELECT 1 FROM LEAVE_REQUEST WHERE attorney_id = %s AND status = 'Approved'
                  AND end_date >= CURDATE())
```

### `feedback`
Feature 13: client feedback per attorney, visible to the Managing Partner only.

Average rating and number of reviews for each attorney. FEEDBACK has no attorney column, so it is joined to CASE to find who handled the case.

```sql
SELECT cas.attorney_id, att_user.name AS attorney_name, AVG(fb.rating) AS average_rating, COUNT(*) AS rating_count
FROM FEEDBACK fb
JOIN `CASE` cas ON cas.case_id = fb.case_id
JOIN `USER` att_user ON att_user.user_id = cas.attorney_id
GROUP BY cas.attorney_id, att_user.name
ORDER BY average_rating DESC
```

Every review with its case, client company and attorney, newest first.

```sql
SELECT att_user.name AS attorney_name, cas.title, cli.company_name,
       fb.rating, fb.`comment`, fb.given_at
FROM FEEDBACK fb
JOIN `CASE` cas ON cas.case_id = fb.case_id
JOIN CLIENT cli ON cli.user_id = cas.client_id
JOIN `USER` att_user ON att_user.user_id = cas.attorney_id
ORDER BY fb.given_at DESC
```

### `leave`
Feature 9: the Pending leave requests.

Pending requests with the attorney's name, earliest start date first.

```sql
SELECT lreq.leave_id, lreq.start_date, lreq.end_date, lreq.attorney_id, att_user.name AS attorney_name FROM LEAVE_REQUEST lreq JOIN `USER` att_user ON att_user.user_id = lreq.attorney_id WHERE lreq.status = 'Pending' ORDER BY lreq.start_date, lreq.leave_id
```

The reasons belonging to those Pending requests.

```sql
SELECT lrsn.leave_id, lrsn.reason FROM LEAVE_REASONS lrsn JOIN LEAVE_REQUEST lreq ON lreq.leave_id = lrsn.leave_id WHERE lreq.status = 'Pending'
```

Ongoing cases of the attorneys who have a Pending request.

```sql
SELECT DISTINCT cas.case_id, cas.title, cas.attorney_id FROM `CASE` cas JOIN LEAVE_REQUEST lreq ON lreq.attorney_id = cas.attorney_id WHERE cas.status = 'Ongoing' AND lreq.status = 'Pending'
```

Attorneys free to take over (no current or upcoming approved leave).

```sql
SELECT gatt.user_id, att_user.name FROM GENERAL_ATTORNEY gatt JOIN `USER` att_user ON att_user.user_id = gatt.user_id WHERE NOT EXISTS (SELECT 1 FROM LEAVE_REQUEST lreq WHERE lreq.attorney_id = gatt.user_id AND lreq.status = 'Approved' AND lreq.end_date >= CURDATE()) ORDER BY att_user.name
```

### `decide_leave`
Feature 9: approve or reject one Pending request.

Which attorney and dates? Lock the request, then the attorney, so no booking can slip in while we check.

```sql
SELECT attorney_id, start_date, end_date FROM LEAVE_REQUEST WHERE leave_id = %s AND status = 'Pending' FOR UPDATE
```

Same lock that booking takes.

```sql
SELECT user_id FROM GENERAL_ATTORNEY WHERE user_id = %s FOR UPDATE
```

Every Ongoing case of this attorney must get a new attorney.

```sql
SELECT case_id FROM `CASE` WHERE attorney_id = %s AND status = 'Ongoing' FOR UPDATE
```

Guarded UPDATE: status and partner_id change together (CHECK requires it), and only while the request is still Pending.

```sql
UPDATE LEAVE_REQUEST SET status = %s, partner_id = %s, rejection_reason = %s WHERE leave_id = %s AND status = 'Pending'
```

## Feature 6
File: `routes/doc_reviews.py`

### `index`
List the logged-in client's own doc reviews with their invoice status.

Only this client's reviews (client_id = session user), newest first, joined to the invoice so the payment status shows next to the review.

```sql
SELECT rev.review_id, rev.title, rev.status, rev.submitted_at,
       inv.invoice_id, inv.amount, inv.status AS payment_status
FROM DOC_REVIEW rev
JOIN INVOICE inv ON inv.invoice_id = rev.invoice_id
WHERE rev.client_id = %s
ORDER BY rev.submitted_at DESC, rev.review_id DESC
```

### `new`
Show the upload form (GET) or create invoice + review in one transaction (POST).

Step 1: create the invoice. The fee comes from config.py, never from the form, so a client cannot choose what to pay.

```sql
INSERT INTO INVOICE (amount, status, issued_date) VALUES (%s, 'Due', CURDATE())
```

Step 2: create the review as Pending with the uploaded PDF stored in document_data, owned by the logged-in client and linked to the invoice (UNIQUE invoice_id: one invoice per review).

```sql
INSERT INTO DOC_REVIEW (title, document_name, document_data, status, client_id, invoice_id) VALUES (%s, %s, %s, 'Pending', %s, %s)
```

### `detail`
Show one of the logged-in client's reviews (404 for anyone else's).

client_id in the WHERE clause means a client can only open their own review; LEFT JOIN USER gives the reviewer's name, or NULL before an attorney accepts.

```sql
SELECT rev.review_id, rev.title, rev.document_name, LENGTH(rev.document_data) AS document_size,
       rev.status, rev.submitted_at, rev.feedback, rev.completed_at,
       inv.invoice_id, inv.amount, inv.status AS payment_status,
       att_user.name AS attorney_name
FROM DOC_REVIEW rev
JOIN INVOICE inv ON inv.invoice_id = rev.invoice_id
LEFT JOIN `USER` att_user ON att_user.user_id = rev.attorney_id
WHERE rev.review_id = %s AND rev.client_id = %s
```

### `document`
Download the PDF of one of the logged-in client's own reviews (404 for anyone else's).

client_id in the WHERE clause: a client can only download their own file.

```sql
SELECT document_name, document_data FROM DOC_REVIEW WHERE review_id = %s AND client_id = %s
```

## Features 7, 8 and Mark Done
File: `routes/attorney.py`

### `reviews`
List the paid Pending reviews anyone can accept, and the reviews this attorney took.

Available reviews: Pending AND the invoice is Paid (join on INVOICE). Pending reviews whose payment is not verified yet never appear here.

```sql
SELECT rev.review_id, rev.title, rev.submitted_at, cli.company_name
FROM DOC_REVIEW rev
JOIN INVOICE inv ON inv.invoice_id = rev.invoice_id
JOIN CLIENT cli ON cli.user_id = rev.client_id
WHERE rev.status = 'Pending' AND inv.status = 'Paid'
ORDER BY rev.submitted_at, rev.review_id
```

Reviews this attorney accepted: In Review first, then Completed.

```sql
SELECT rev.review_id, rev.title, rev.status, rev.submitted_at, rev.completed_at, cli.company_name
FROM DOC_REVIEW rev
JOIN CLIENT cli ON cli.user_id = rev.client_id
WHERE rev.attorney_id = %s
ORDER BY (rev.status = 'Completed'), rev.submitted_at, rev.review_id
```

### `review`
Show one review: a paid Pending one (to decide) or one this attorney took.

Visibility rule in one WHERE: (Pending and Paid) OR assigned to me. Anything else (unpaid, or another attorney's) is treated as not found.

```sql
SELECT rev.review_id, rev.title, rev.document_name, LENGTH(rev.document_data) AS document_size,
       rev.status, rev.submitted_at,
       rev.feedback, rev.completed_at, rev.attorney_id,
       cli.company_name, cli_user.name AS client_name
FROM DOC_REVIEW rev
JOIN INVOICE inv ON inv.invoice_id = rev.invoice_id
JOIN CLIENT cli ON cli.user_id = rev.client_id
JOIN `USER` cli_user ON cli_user.user_id = rev.client_id
WHERE rev.review_id = %s
  AND ((rev.status = 'Pending' AND inv.status = 'Paid') OR rev.attorney_id = %s)
```

### `document`
Download the client's PDF. Same visibility rule as the review page.

Only a paid Pending review, or one assigned to this attorney, can be downloaded.

```sql
SELECT rev.document_name, rev.document_data
FROM DOC_REVIEW rev
JOIN INVOICE inv ON inv.invoice_id = rev.invoice_id
WHERE rev.review_id = %s
  AND ((rev.status = 'Pending' AND inv.status = 'Paid') OR rev.attorney_id = %s)
```

### `accept`
Accept a paid Pending review: it becomes In Review and is assigned to this attorney.

Step 1: lock my own row (leave approval takes the same lock).

```sql
SELECT user_id FROM GENERAL_ATTORNEY WHERE user_id = %s FOR UPDATE
```

Step 2: an attorney on approved leave today cannot accept.

```sql
SELECT leave_id FROM LEAVE_REQUEST WHERE attorney_id = %s AND status = 'Approved' AND CURDATE() BETWEEN start_date AND end_date
```

Step 3, atomic check-and-set: only a review that is STILL Pending and whose invoice is Paid (subquery) is taken, so two attorneys cannot both accept it. status and attorney_id change together, as the CHECK on DOC_REVIEW requires.

```sql
UPDATE DOC_REVIEW
SET status = 'In Review', attorney_id = %s
WHERE review_id = %s
  AND status = 'Pending'
  AND invoice_id IN (SELECT invoice_id FROM INVOICE WHERE status = 'Paid')
```

### `complete`
Submit feedback: the review becomes Completed with feedback and completion time.

Only the attorney who accepted it, and only while it is In Review. status, feedback and completed_at are set in ONE statement because the CHECK on DOC_REVIEW requires all three together for a Completed review.

```sql
UPDATE DOC_REVIEW
SET status = 'Completed', feedback = %s, completed_at = NOW()
WHERE review_id = %s AND attorney_id = %s AND status = 'In Review'
```

### `mark_done`
Mark one of the logged-in attorney's Ongoing cases as Done.

Guarded UPDATE: changes a row only if the case is assigned to this attorney AND is still Ongoing. Otherwise 0 rows change.

```sql
UPDATE `CASE` SET status = 'Done' WHERE case_id = %s AND attorney_id = %s AND status = 'Ongoing' AND EXISTS (SELECT 1 FROM INVOICE inv WHERE inv.invoice_id = `CASE`.invoice_id AND inv.status = 'Paid')
```

### `leave`
Feature 8: apply for leave and see my own requests.

Lock my row so two requests cannot both pass the overlap check.

```sql
SELECT user_id FROM GENERAL_ATTORNEY WHERE user_id = %s FOR UPDATE
```

Do I already have a Pending or Approved request covering any of these days?

```sql
SELECT leave_id FROM LEAVE_REQUEST WHERE attorney_id = %s AND status <> 'Rejected' AND start_date <= %s AND end_date >= %s
```

Step 1: the request itself, Pending, with partner_id left NULL.

```sql
INSERT INTO LEAVE_REQUEST (start_date, end_date, status, attorney_id) VALUES (%s, %s, 'Pending', %s)
```

Step 2: one row per reason (multivalued attribute, its own table).

```sql
INSERT INTO LEAVE_REASONS (leave_id, reason) VALUES (%s, %s)
```

Only my own requests, newest first.

```sql
SELECT leave_id, start_date, end_date, status, rejection_reason FROM LEAVE_REQUEST WHERE attorney_id = %s ORDER BY leave_id DESC
```

The reasons of my own requests only (joined to filter by attorney).

```sql
SELECT lrsn.leave_id, lrsn.reason FROM LEAVE_REASONS lrsn JOIN LEAVE_REQUEST lreq ON lreq.leave_id = lrsn.leave_id WHERE lreq.attorney_id = %s
```

## Feature 10
File: `routes/dashboard.py`

### `index`
Cases with client, attorney, case status and payment status.

One row per case. CLIENT, USER (client's name) and INVOICE always exist, so JOIN. A Pending case has no attorney, so LEFT JOIN keeps it in the list. The WHERE clause limits rows by role: Admin and Managing Partner see all, a client sees their own cases, a General Attorney the cases they handle. LAWYER is not joined, so salary is never read.

```sql
SELECT cas.case_id, cas.title, cas.status, cas.attorney_id,
       cli.company_name, cli_user.name AS client_name,
       att_user.name AS attorney_name, inv.status AS payment_status
FROM `CASE` cas
JOIN CLIENT cli ON cli.user_id = cas.client_id
JOIN `USER` cli_user ON cli_user.user_id = cli.user_id
JOIN INVOICE inv ON inv.invoice_id = cas.invoice_id
LEFT JOIN `USER` att_user ON att_user.user_id = cas.attorney_id
WHERE %s IN ('admin', 'Managing Partner')
   OR (%s = 'client' AND cas.client_id = %s)
   OR (%s = 'General Attorney' AND cas.attorney_id = %s)
ORDER BY cas.case_id DESC
```

## Feature 11
File: `routes/consultations.py`

### `new_booking_count`
Upcoming bookings a lawyer has not opened yet (shown as the notification).

Bookings for this lawyer newer than the last one they have looked at.

```sql
SELECT COUNT(*) FROM CONSULTATION WHERE lawyer_id = %s AND consultation_id > %s AND consult_date >= %s
```

### `index`
The slot list for every General Attorney, and the viewer's own consultations.

Only General Attorneys can be booked; the Managing Partner is not listed.

```sql
SELECT gatt.user_id, att_user.name FROM GENERAL_ATTORNEY gatt JOIN `USER` att_user ON att_user.user_id = gatt.user_id ORDER BY att_user.name
```

Every booking from today on. They decide which slots are taken.

```sql
SELECT lawyer_id, consult_date, start_time, end_time, client_id FROM CONSULTATION WHERE consult_date >= %s
```

Approved leave that has not ended yet.

```sql
SELECT attorney_id, start_date, end_date FROM LEAVE_REQUEST WHERE status = 'Approved' AND end_date >= %s
```

My consultations only, with the client's name and company.

```sql
SELECT cons.consultation_id, cons.consult_date, cons.start_time, cons.end_time,
       law_user.name AS lawyer_name, cli_user.name AS client_name, cli.company_name
FROM CONSULTATION cons
JOIN `USER` law_user ON law_user.user_id = cons.lawyer_id
JOIN CLIENT cli ON cli.user_id = cons.client_id
JOIN `USER` cli_user ON cli_user.user_id = cli.user_id
WHERE (%s = 'client' AND cons.client_id = %s)
   OR (%s = 'lawyer' AND cons.lawyer_id = %s)
ORDER BY cons.consult_date, cons.start_time
```

### `book`
A client books one listed slot.

Lock my own CLIENT row too, so two of my bookings cannot run at once.

```sql
SELECT user_id FROM CLIENT WHERE user_id = %s FOR UPDATE
```

Step 1: lock this attorney's row (a Managing Partner is not in this table). A second booking for the same lawyer waits here until this transaction commits or rolls back.

```sql
SELECT user_id FROM GENERAL_ATTORNEY WHERE user_id = %s FOR UPDATE
```

Step 2: is anything already booked over this slot?

```sql
SELECT consultation_id FROM CONSULTATION WHERE lawyer_id = %s AND consult_date = %s AND start_time < %s AND end_time > %s
```

Is the attorney on approved leave that day?

```sql
SELECT leave_id FROM LEAVE_REQUEST WHERE attorney_id = %s AND status = 'Approved' AND %s BETWEEN start_date AND end_date
```

Do I already have a consultation at this time with anyone?

```sql
SELECT consultation_id FROM CONSULTATION WHERE client_id = %s AND consult_date = %s AND start_time < %s AND end_time > %s
```

Step 3: insert while still holding the lock.

```sql
INSERT INTO CONSULTATION (consult_date, start_time, end_time, client_id, lawyer_id) VALUES (%s, %s, %s, %s, %s)
```

### `cancel`
A client cancels their own upcoming consultation; the slot opens again.

Guarded DELETE: only my own booking, and only if it has not started yet.

```sql
DELETE FROM CONSULTATION WHERE consultation_id = %s AND client_id = %s AND (consult_date > %s OR (consult_date = %s AND start_time > %s))
```

## Feature 12
File: `routes/payments.py`

### `client_due`
The logged-in client's own Due invoices (cases and doc reviews) with payment state.

An invoice belongs either to a CASE or to a DOC_REVIEW, so the two are combined with UNION ALL into one derived table (bill). The client_id filter keeps this to the client's own invoices; only Due ones are listed. LEFT JOIN PAYMENT: pay.payment_id is NULL when nothing was paid yet (Pay now), otherwise the payment is waiting for an Admin to verify it.

```sql
SELECT inv.invoice_id, inv.amount, inv.issued_date, bill.item_type, bill.item_title,
       pay.payment_id, pay.method, pay.paid_at
FROM INVOICE inv
JOIN (SELECT invoice_id, 'Case' AS item_type, title AS item_title, client_id FROM `CASE`
      UNION ALL
      SELECT invoice_id, 'Doc review', title, client_id FROM DOC_REVIEW) bill
  ON bill.invoice_id = inv.invoice_id
LEFT JOIN PAYMENT pay ON pay.invoice_id = inv.invoice_id
WHERE bill.client_id = %s AND inv.status = 'Due'
ORDER BY inv.issued_date, inv.invoice_id
```

### `pay`
Simulated payment: save an unverified PAYMENT for this client, in one transaction.

Step 1: lock the invoice row (so a double click or two tabs cannot pay twice) and make sure it is THIS client's own invoice (a case or doc review of theirs).

```sql
SELECT inv.amount, inv.status
FROM INVOICE inv
WHERE inv.invoice_id = %s
  AND (EXISTS (SELECT 1 FROM `CASE` cas
               WHERE cas.invoice_id = inv.invoice_id AND cas.client_id = %s)
    OR EXISTS (SELECT 1 FROM DOC_REVIEW rev
               WHERE rev.invoice_id = inv.invoice_id AND rev.client_id = %s)) FOR UPDATE
```

Step 2: only one payment per invoice (UNIQUE(PAYMENT.invoice_id) is the backstop).

```sql
SELECT payment_id FROM PAYMENT WHERE invoice_id = %s
```

Step 3: save the payment as UNVERIFIED. The amount is copied from the invoice (never from the form); admin_id and verified_at stay NULL until an Admin verifies.

```sql
INSERT INTO PAYMENT (amount, paid_at, method, invoice_id, admin_id, verified_at, client_id) VALUES (%s, NOW(), %s, %s, NULL, NULL, %s)
```

### `admin_list`
Payments awaiting verification, and Due invoices nobody has paid yet.

Unverified payments (admin_id IS NULL), each with its invoice and what it is for (derived table of cases + doc reviews). Oldest payment first.

```sql
SELECT pay.payment_id, pay.amount, pay.method, pay.paid_at,
       inv.invoice_id, bill.item_type, bill.item_title, cli_user.name AS client_name, cli.company_name
FROM PAYMENT pay
JOIN CLIENT cli ON cli.user_id = pay.client_id
JOIN `USER` cli_user ON cli_user.user_id = pay.client_id
JOIN INVOICE inv ON inv.invoice_id = pay.invoice_id
JOIN (SELECT invoice_id, 'Case' AS item_type, title AS item_title FROM `CASE`
      UNION ALL
      SELECT invoice_id, 'Doc review', title FROM DOC_REVIEW) bill
  ON bill.invoice_id = inv.invoice_id
WHERE pay.admin_id IS NULL
ORDER BY pay.paid_at, pay.payment_id
```

Due invoices with NO payment at all (the client has not paid in the app), with the client each one belongs to. These can still be recorded offline by the Admin.

```sql
SELECT inv.invoice_id, inv.amount, inv.issued_date, bill.item_type, bill.item_title,
       cli_user.name AS client_name, cli.company_name
FROM INVOICE inv
JOIN (SELECT invoice_id, 'Case' AS item_type, title AS item_title, client_id FROM `CASE`
      UNION ALL
      SELECT invoice_id, 'Doc review', title, client_id FROM DOC_REVIEW) bill
  ON bill.invoice_id = inv.invoice_id
JOIN CLIENT cli ON cli.user_id = bill.client_id
JOIN `USER` cli_user ON cli_user.user_id = bill.client_id
WHERE inv.status = 'Due'
  AND NOT EXISTS (SELECT 1 FROM PAYMENT pay WHERE pay.invoice_id = inv.invoice_id)
ORDER BY inv.issued_date, inv.invoice_id
```

### `admin_verify`
Verify an unverified payment and mark its invoice Paid, in one transaction.

Lock order is always invoice first, then payment (the same order as declining a case), so the two actions wait for each other instead of deadlocking.

```sql
SELECT invoice_id FROM PAYMENT WHERE payment_id = %s
```

```sql
SELECT invoice_id FROM INVOICE WHERE invoice_id = %s FOR UPDATE
```

Step 1: lock the payment row and require that nobody verified or rejected it yet.

```sql
SELECT payment_id, invoice_id, admin_id FROM PAYMENT WHERE payment_id = %s FOR UPDATE
```

Step 2: record the verifying Admin and the time, but only while still unverified.

```sql
UPDATE PAYMENT SET admin_id = %s, verified_at = NOW() WHERE payment_id = %s AND admin_id IS NULL
```

Step 3: mark the invoice Paid, but only if it is still Due.

```sql
UPDATE INVOICE SET status = 'Paid' WHERE invoice_id = %s AND status = 'Due'
```

### `admin_reject`
Reject an unverified payment: delete it, so the client can pay again.

Lock order is always invoice first, then payment (the same order as declining a case), so the two actions wait for each other instead of deadlocking.

```sql
SELECT invoice_id FROM PAYMENT WHERE payment_id = %s
```

```sql
SELECT invoice_id FROM INVOICE WHERE invoice_id = %s FOR UPDATE
```

Step 1: lock the payment row and require that it is still unverified.

```sql
SELECT payment_id, invoice_id, admin_id FROM PAYMENT WHERE payment_id = %s FOR UPDATE
```

Step 2: delete the payment, only while it is still unverified.

```sql
DELETE FROM PAYMENT WHERE payment_id = %s AND admin_id IS NULL
```

### `_form_data`
Load the invoice with what it is for, its client and any payment, for the record form.

One invoice with its kind, item and owning client (derived table of cases + doc reviews). LEFT JOIN PAYMENT tells us whether a payment already exists for it.

```sql
SELECT inv.invoice_id, inv.amount, inv.status, inv.issued_date, bill.item_type, bill.item_title, bill.client_id,
       pay.payment_id, cli_user.name AS client_name, cli.company_name
FROM INVOICE inv
JOIN (SELECT invoice_id, 'Case' AS item_type, title AS item_title, client_id FROM `CASE`
      UNION ALL
      SELECT invoice_id, 'Doc review', title, client_id FROM DOC_REVIEW) bill
  ON bill.invoice_id = inv.invoice_id
JOIN CLIENT cli ON cli.user_id = bill.client_id
JOIN `USER` cli_user ON cli_user.user_id = bill.client_id
LEFT JOIN PAYMENT pay ON pay.invoice_id = inv.invoice_id
WHERE inv.invoice_id = %s
```

### `admin_record`
Fallback: record an offline payment, already verified (GET shows the form, POST saves).

Step 1: lock this invoice row so two Admins (or a client paying in the app) cannot touch it at once, and re-check that it is still Due.

```sql
SELECT amount, status FROM INVOICE WHERE invoice_id = %s FOR UPDATE
```

Step 1b: a payment may have been submitted by the client in the meantime.

```sql
SELECT payment_id FROM PAYMENT WHERE invoice_id = %s
```

Step 2: insert the payment ALREADY VERIFIED: amount copied from the invoice (never from the form), admin_id = the logged-in Admin, verified_at = now.

```sql
INSERT INTO PAYMENT (amount, paid_at, method, invoice_id, admin_id, verified_at, client_id) VALUES (%s, NOW(), %s, %s, %s, NOW(), %s)
```

Step 3: mark the invoice Paid, but only if it is still Due.

```sql
UPDATE INVOICE SET status = 'Paid' WHERE invoice_id = %s AND status = 'Due'
```

## Login
File: `routes/auth.py`

### `login`
Show the login form (GET) or check email + password (POST).

Find the account with this (UNIQUE) email; The USER_ROLE view says which subclass table holds the user; no row there gives NULL role.

```sql
SELECT usr.user_id, usr.name, usr.password_hash, urole.role, urole.lawyer_type
FROM `USER` usr
LEFT JOIN USER_ROLE urole ON urole.user_id = usr.user_id
WHERE usr.email = %s
```

## Passwords
File: `routes/account.py`

### `password`
Change my own password (needs the current one).

My stored hash (the ID comes from the session, never from the form).

```sql
SELECT password_hash FROM `USER` WHERE user_id = %s
```

Store only the hash of the new password.

```sql
UPDATE `USER` SET password_hash = %s WHERE user_id = %s
```

### `reset`
Admin sets a temporary password for another user who forgot theirs.

Never the Admin's own account: that one uses the change page.

```sql
UPDATE `USER` SET password_hash = %s WHERE user_id = %s AND user_id <> %s
```

A reset also lifts the login lock for that user.

```sql
SELECT email FROM `USER` WHERE user_id = %s
```

Everyone except me, for the dropdown.

```sql
SELECT user_id, name, email FROM `USER` WHERE user_id <> %s ORDER BY name
```

## Removed accounts
File: `access.py`

### `drop_removed_account`
Log out a session whose account no longer exists (for example a removed lawyer).

Does the logged-in user still exist with the same role?

```sql
SELECT user_id FROM USER_ROLE WHERE user_id = %s AND role = %s
```

## On-leave badge
File: `leave_status.py`

### `on_leave_today`
{attorney_id: last day of leave}. Needs a dictionary cursor.

Approved leave that covers today.

```sql
SELECT attorney_id, end_date FROM LEAVE_REQUEST WHERE status = 'Approved' AND CURDATE() BETWEEN start_date AND end_date
```
