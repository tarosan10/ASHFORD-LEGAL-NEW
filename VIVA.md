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

LEFT JOIN keeps types with no cases; COUNT(c.case_id) is then 0.

```sql
SELECT t.type_id, t.type_name, t.fee, COUNT(c.case_id) AS cases FROM CASE_TYPE t LEFT JOIN `CASE` c ON c.type_id = t.type_id GROUP BY t.type_id, t.type_name, t.fee ORDER BY t.type_name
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
SELECT l.user_id, u.name, u.email, r.lawyer_type, l.monthly_salary, l.registration_number, g.desk_number, m.appointed_date FROM LAWYER l JOIN `USER` u ON u.user_id = l.user_id JOIN USER_ROLE r ON r.user_id = l.user_id AND r.role = 'lawyer' LEFT JOIN GENERAL_ATTORNEY g ON g.user_id = l.user_id LEFT JOIN MANAGING_PARTNER m ON m.user_id = l.user_id ORDER BY u.name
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
SELECT u.name, u.email, c.company_name, c.company_address, c.contact_phone FROM CLIENT c JOIN `USER` u ON u.user_id = c.user_id ORDER BY c.company_name
```

## Features 4 and 13, case documents
File: `routes/cases.py`

### `index`
List the logged-in client's own cases.

Only this client's cases. JOIN gives the type name and the invoice; LEFT JOIN keeps Pending cases, which have no attorney yet.

```sql
SELECT c.case_id, c.title, c.status, c.decline_reason, c.filed_date, t.type_name,
       i.amount, i.status AS payment_status, u.name AS attorney_name
FROM `CASE` c
JOIN CASE_TYPE t ON t.type_id = c.type_id
JOIN INVOICE i ON i.invoice_id = c.invoice_id
LEFT JOIN `USER` u ON u.user_id = c.attorney_id
WHERE c.client_id = %s
ORDER BY c.filed_date DESC, c.case_id DESC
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
SELECT d.document_id, d.case_id, d.document_name
FROM CASE_DOCUMENT d
JOIN `CASE` c ON c.case_id = d.case_id
WHERE %s = 'Managing Partner'
   OR (%s = 'client' AND c.client_id = %s)
   OR (%s = 'General Attorney' AND c.attorney_id = %s)
ORDER BY d.document_id
```

### `case_document`
Download one case document (404 unless the viewer may see that case).

The same visibility rule is part of the WHERE clause, so changing the ID in the URL cannot open someone else's file.

```sql
SELECT d.document_name, d.document_data
FROM CASE_DOCUMENT d
JOIN `CASE` c ON c.case_id = d.case_id
WHERE d.document_id = %s
  AND (%s = 'Managing Partner'
       OR (%s = 'client' AND c.client_id = %s)
       OR (%s = 'General Attorney' AND c.attorney_id = %s))
```

## Features 5, 9, reassignment and feedback view
File: `routes/partner.py`

### `cover_consultations`
Give each upcoming booking in the leave dates to a free colleague, or remove it.

Bookings of this attorney inside the leave that have not started yet.

```sql
SELECT k.consultation_id, k.consult_date, k.start_time, k.end_time, k.client_id, c.company_name, c.contact_phone FROM CONSULTATION k JOIN CLIENT c ON c.user_id = k.client_id WHERE k.lawyer_id = %s AND k.consult_date BETWEEN %s AND %s AND (k.consult_date > %s OR (k.consult_date = %s AND k.start_time > %s)) FOR UPDATE
```

One General Attorney who is not on leave that day and not booked at that time.

```sql
SELECT g.user_id, u.name FROM GENERAL_ATTORNEY g JOIN `USER` u ON u.user_id = g.user_id WHERE g.user_id <> %s AND NOT EXISTS (SELECT 1 FROM LEAVE_REQUEST l WHERE l.attorney_id = g.user_id AND l.status = 'Approved' AND %s BETWEEN l.start_date AND l.end_date) AND NOT EXISTS (SELECT 1 FROM CONSULTATION k WHERE k.lawyer_id = g.user_id AND k.consult_date = %s AND k.start_time < %s AND k.end_time > %s) ORDER BY g.user_id LIMIT 1 FOR UPDATE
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
SELECT i.invoice_id, i.status FROM `CASE` c JOIN INVOICE i ON i.invoice_id = c.invoice_id WHERE c.case_id = %s AND c.status = 'Pending' FOR UPDATE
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
SELECT c.case_id, c.title, c.description, c.filed_date, cl.company_name,
       t.type_name, i.status AS payment_status
FROM `CASE` c
JOIN CLIENT cl ON cl.user_id = c.client_id
JOIN CASE_TYPE t ON t.type_id = c.type_id
JOIN INVOICE i ON i.invoice_id = c.invoice_id
WHERE c.status = 'Pending'
ORDER BY c.filed_date, c.case_id
```

Every General Attorney (the name comes from USER).

```sql
SELECT g.user_id, u.name FROM GENERAL_ATTORNEY g JOIN `USER` u ON u.user_id = g.user_id ORDER BY u.name
```

Approved leave that has not ended yet, shown next to each name.

```sql
SELECT attorney_id, start_date, end_date FROM LEAVE_REQUEST WHERE status = 'Approved' AND end_date >= CURDATE() ORDER BY start_date DESC
```

Ongoing cases with their current attorney, for reassignment.

```sql
SELECT c.case_id, c.title, c.attorney_id, u.name AS attorney_name FROM `CASE` c JOIN `USER` u ON u.user_id = c.attorney_id WHERE c.status = 'Ongoing' ORDER BY c.case_id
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
SELECT c.attorney_id, u.name AS attorney_name, AVG(f.rating) AS average, COUNT(*) AS total
FROM FEEDBACK f
JOIN `CASE` c ON c.case_id = f.case_id
JOIN `USER` u ON u.user_id = c.attorney_id
GROUP BY c.attorney_id, u.name
ORDER BY average DESC
```

Every review with its case, client company and attorney, newest first.

```sql
SELECT u.name AS attorney_name, c.title, cl.company_name,
       f.rating, f.`comment`, f.given_at
FROM FEEDBACK f
JOIN `CASE` c ON c.case_id = f.case_id
JOIN CLIENT cl ON cl.user_id = c.client_id
JOIN `USER` u ON u.user_id = c.attorney_id
ORDER BY f.given_at DESC
```

### `leave`
Feature 9: the Pending leave requests.

Pending requests with the attorney's name, earliest start date first.

```sql
SELECT l.leave_id, l.start_date, l.end_date, l.attorney_id, u.name AS attorney_name FROM LEAVE_REQUEST l JOIN `USER` u ON u.user_id = l.attorney_id WHERE l.status = 'Pending' ORDER BY l.start_date, l.leave_id
```

The reasons belonging to those Pending requests.

```sql
SELECT r.leave_id, r.reason FROM LEAVE_REASONS r JOIN LEAVE_REQUEST l ON l.leave_id = r.leave_id WHERE l.status = 'Pending'
```

Ongoing cases of the attorneys who have a Pending request.

```sql
SELECT DISTINCT c.case_id, c.title, c.attorney_id FROM `CASE` c JOIN LEAVE_REQUEST l ON l.attorney_id = c.attorney_id WHERE c.status = 'Ongoing' AND l.status = 'Pending'
```

Attorneys free to take over (no current or upcoming approved leave).

```sql
SELECT g.user_id, u.name FROM GENERAL_ATTORNEY g JOIN `USER` u ON u.user_id = g.user_id WHERE NOT EXISTS (SELECT 1 FROM LEAVE_REQUEST l WHERE l.attorney_id = g.user_id AND l.status = 'Approved' AND l.end_date >= CURDATE()) ORDER BY u.name
```

### `decide_leave`
Feature 9: approve or reject one Pending request.

Which attorney and dates? Lock the request, then the attorney, so no booking can slip in while we check.

```sql
SELECT attorney_id, start_date, end_date FROM LEAVE_REQUEST WHERE leave_id = %s FOR UPDATE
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
SELECT d.review_id, d.title, d.status, d.submitted_at,
       i.invoice_id, i.amount, i.status AS payment_status
FROM DOC_REVIEW d
JOIN INVOICE i ON i.invoice_id = d.invoice_id
WHERE d.client_id = %s
ORDER BY d.submitted_at DESC, d.review_id DESC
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
SELECT d.review_id, d.title, d.document_name, LENGTH(d.document_data) AS document_size,
       d.status, d.submitted_at, d.feedback, d.completed_at,
       i.invoice_id, i.amount, i.status AS payment_status,
       u.name AS attorney_name
FROM DOC_REVIEW d
JOIN INVOICE i ON i.invoice_id = d.invoice_id
LEFT JOIN `USER` u ON u.user_id = d.attorney_id
WHERE d.review_id = %s AND d.client_id = %s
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
SELECT d.review_id, d.title, d.submitted_at, c.company_name
FROM DOC_REVIEW d
JOIN INVOICE i ON i.invoice_id = d.invoice_id
JOIN CLIENT c ON c.user_id = d.client_id
WHERE d.status = 'Pending' AND i.status = 'Paid'
ORDER BY d.submitted_at, d.review_id
```

Reviews this attorney accepted: In Review first, then Completed.

```sql
SELECT d.review_id, d.title, d.status, d.submitted_at, d.completed_at, c.company_name
FROM DOC_REVIEW d
JOIN CLIENT c ON c.user_id = d.client_id
WHERE d.attorney_id = %s
ORDER BY (d.status = 'Completed'), d.submitted_at, d.review_id
```

### `review`
Show one review: a paid Pending one (to decide) or one this attorney took.

Visibility rule in one WHERE: (Pending and Paid) OR assigned to me. Anything else (unpaid, or another attorney's) is treated as not found.

```sql
SELECT d.review_id, d.title, d.document_name, LENGTH(d.document_data) AS document_size,
       d.status, d.submitted_at,
       d.feedback, d.completed_at, d.attorney_id,
       c.company_name, u.name AS client_name
FROM DOC_REVIEW d
JOIN INVOICE i ON i.invoice_id = d.invoice_id
JOIN CLIENT c ON c.user_id = d.client_id
JOIN `USER` u ON u.user_id = d.client_id
WHERE d.review_id = %s
  AND ((d.status = 'Pending' AND i.status = 'Paid') OR d.attorney_id = %s)
```

### `document`
Download the client's PDF. Same visibility rule as the review page.

Only a paid Pending review, or one assigned to this attorney, can be downloaded.

```sql
SELECT d.document_name, d.document_data
FROM DOC_REVIEW d
JOIN INVOICE i ON i.invoice_id = d.invoice_id
WHERE d.review_id = %s
  AND ((d.status = 'Pending' AND i.status = 'Paid') OR d.attorney_id = %s)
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
UPDATE `CASE` SET status = 'Done' WHERE case_id = %s AND attorney_id = %s AND status = 'Ongoing' AND EXISTS (SELECT 1 FROM INVOICE i WHERE i.invoice_id = `CASE`.invoice_id AND i.status = 'Paid')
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
SELECT r.leave_id, r.reason FROM LEAVE_REASONS r JOIN LEAVE_REQUEST l ON l.leave_id = r.leave_id WHERE l.attorney_id = %s
```

## Feature 10
File: `routes/dashboard.py`

### `index`
Cases with client, attorney, case status and payment status.

One row per case. CLIENT, USER (client's name) and INVOICE always exist, so JOIN. A Pending case has no attorney, so LEFT JOIN keeps it in the list. The WHERE clause limits rows by role: Admin and Managing Partner see all, a client sees their own cases, a General Attorney the cases they handle. LAWYER is not joined, so salary is never read.

```sql
SELECT c.case_id, c.title, c.status, c.attorney_id,
       cl.company_name, cu.name AS client_name,
       au.name AS attorney_name, i.status AS payment_status
FROM `CASE` c
JOIN CLIENT cl ON cl.user_id = c.client_id
JOIN `USER` cu ON cu.user_id = cl.user_id
JOIN INVOICE i ON i.invoice_id = c.invoice_id
LEFT JOIN `USER` au ON au.user_id = c.attorney_id
WHERE %s IN ('admin', 'Managing Partner')
   OR (%s = 'client' AND c.client_id = %s)
   OR (%s = 'General Attorney' AND c.attorney_id = %s)
ORDER BY c.case_id DESC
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
SELECT g.user_id, u.name FROM GENERAL_ATTORNEY g JOIN `USER` u ON u.user_id = g.user_id ORDER BY u.name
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
SELECT k.consultation_id, k.consult_date, k.start_time, k.end_time,
       lu.name AS lawyer_name, cu.name AS client_name, cl.company_name
FROM CONSULTATION k
JOIN `USER` lu ON lu.user_id = k.lawyer_id
JOIN CLIENT cl ON cl.user_id = k.client_id
JOIN `USER` cu ON cu.user_id = cl.user_id
WHERE (%s = 'client' AND k.client_id = %s)
   OR (%s = 'lawyer' AND k.lawyer_id = %s)
ORDER BY k.consult_date, k.start_time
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

An invoice belongs either to a CASE or to a DOC_REVIEW, so the two are combined with UNION ALL into one derived table (x). The client_id filter keeps this to the client's own invoices; only Due ones are listed. LEFT JOIN PAYMENT: p.payment_id is NULL when nothing was paid yet (Pay now), otherwise the payment is waiting for an Admin to verify it.

```sql
SELECT i.invoice_id, i.amount, i.issued_date, x.kind, x.item,
       p.payment_id, p.method, p.paid_at
FROM INVOICE i
JOIN (SELECT invoice_id, 'Case' AS kind, title AS item, client_id FROM `CASE`
      UNION ALL
      SELECT invoice_id, 'Doc review', title, client_id FROM DOC_REVIEW) x
  ON x.invoice_id = i.invoice_id
LEFT JOIN PAYMENT p ON p.invoice_id = i.invoice_id
WHERE x.client_id = %s AND i.status = 'Due'
ORDER BY i.issued_date, i.invoice_id
```

### `pay`
Simulated payment: save an unverified PAYMENT for this client, in one transaction.

Step 1: lock the invoice row (so a double click or two tabs cannot pay twice) and make sure it is THIS client's own invoice (a case or doc review of theirs).

```sql
SELECT i.amount, i.status
FROM INVOICE i
WHERE i.invoice_id = %s
  AND (EXISTS (SELECT 1 FROM `CASE` c
               WHERE c.invoice_id = i.invoice_id AND c.client_id = %s)
    OR EXISTS (SELECT 1 FROM DOC_REVIEW d
               WHERE d.invoice_id = i.invoice_id AND d.client_id = %s)) FOR UPDATE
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
SELECT p.payment_id, p.amount, p.method, p.paid_at,
       i.invoice_id, x.kind, x.item, u.name AS client_name, c.company_name
FROM PAYMENT p
JOIN CLIENT c ON c.user_id = p.client_id
JOIN `USER` u ON u.user_id = p.client_id
JOIN INVOICE i ON i.invoice_id = p.invoice_id
JOIN (SELECT invoice_id, 'Case' AS kind, title AS item FROM `CASE`
      UNION ALL
      SELECT invoice_id, 'Doc review', title FROM DOC_REVIEW) x
  ON x.invoice_id = i.invoice_id
WHERE p.admin_id IS NULL
ORDER BY p.paid_at, p.payment_id
```

Due invoices with NO payment at all (the client has not paid in the app), with the client each one belongs to. These can still be recorded offline by the Admin.

```sql
SELECT i.invoice_id, i.amount, i.issued_date, x.kind, x.item,
       u.name AS client_name, c.company_name
FROM INVOICE i
JOIN (SELECT invoice_id, 'Case' AS kind, title AS item, client_id FROM `CASE`
      UNION ALL
      SELECT invoice_id, 'Doc review', title, client_id FROM DOC_REVIEW) x
  ON x.invoice_id = i.invoice_id
JOIN CLIENT c ON c.user_id = x.client_id
JOIN `USER` u ON u.user_id = x.client_id
WHERE i.status = 'Due'
  AND NOT EXISTS (SELECT 1 FROM PAYMENT p WHERE p.invoice_id = i.invoice_id)
ORDER BY i.issued_date, i.invoice_id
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
SELECT i.invoice_id, i.amount, i.status, i.issued_date, x.kind, x.item, x.client_id,
       p.payment_id, u.name AS client_name, c.company_name
FROM INVOICE i
JOIN (SELECT invoice_id, 'Case' AS kind, title AS item, client_id FROM `CASE`
      UNION ALL
      SELECT invoice_id, 'Doc review', title, client_id FROM DOC_REVIEW) x
  ON x.invoice_id = i.invoice_id
JOIN CLIENT c ON c.user_id = x.client_id
JOIN `USER` u ON u.user_id = x.client_id
LEFT JOIN PAYMENT p ON p.invoice_id = i.invoice_id
WHERE i.invoice_id = %s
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
SELECT u.user_id, u.name, u.password_hash, r.role, r.lawyer_type
FROM `USER` u
LEFT JOIN USER_ROLE r ON r.user_id = u.user_id
WHERE u.email = %s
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
