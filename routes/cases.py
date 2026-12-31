"""Feature 4: Case Registration (client side).

In ONE transaction: read the case type's fee, create the INVOICE (Due), then the
CASE (Pending) pointing at it. The fee never comes from the form.
"""
from flask import Blueprint, abort, flash, redirect, render_template, request, session, url_for

from access import client_required, login_required
from db import get_connection
from documents import check_pdf, pdf_download

bp = Blueprint("cases", __name__, url_prefix="/cases")

TITLE_MAX = 200          # CASE.title is VARCHAR(200)
DESCRIPTION_MAX = 5000
COMMENT_MAX = 2000
MAX_FILES = 3


@bp.route("/")
@client_required
def index():
    """List the logged-in client's own cases."""
    conn = get_connection()
    try:
        cur = conn.cursor(dictionary=True)
        # Only this client's cases. JOIN gives the type name and the invoice;
        # LEFT JOIN keeps Pending cases, which have no attorney yet.
        cur.execute(
            """
            SELECT cas.case_id, cas.title, cas.status, cas.decline_reason, cas.filed_date, ctype.type_name,
                   inv.amount, inv.status AS payment_status, att_user.name AS attorney_name
            FROM `CASE` cas
            JOIN CASE_TYPE ctype ON ctype.type_id = cas.type_id
            JOIN INVOICE inv ON inv.invoice_id = cas.invoice_id
            LEFT JOIN `USER` att_user ON att_user.user_id = cas.attorney_id
            WHERE cas.client_id = %s
            ORDER BY cas.filed_date DESC, cas.case_id DESC
            """,
            (session["user_id"],),
        )
        cases = cur.fetchall()
        documents = visible_documents(cur, "client", session["user_id"])
        cur.close()
    finally:
        conn.close()
    return render_template("cases/index.html", cases=cases, documents=documents)


@bp.route("/new", methods=["GET", "POST"])
@client_required
def new():
    """Show the form (GET) or create the invoice and the case together (POST)."""
    title = request.form.get("title", "").strip()
    description = request.form.get("description", "").strip()
    type_id = request.form.get("type_id", type=int)

    conn = get_connection()
    try:
        cur = conn.cursor(dictionary=True)
        # All case types with their fixed fee, for the dropdown.
        cur.execute("SELECT type_id, type_name, fee FROM CASE_TYPE ORDER BY type_name")
        types = cur.fetchall()

        def form(status=200):
            return render_template("cases/new.html", types=types, title=title,
                                   description=description, type_id=type_id), status

        if request.method == "GET":
            return form()

        errors = []
        if not title or len(title) > TITLE_MAX:
            errors.append(f"Enter a title of at most {TITLE_MAX} characters.")
        if len(description) > DESCRIPTION_MAX:
            errors.append(f"The description can be at most {DESCRIPTION_MAX} characters.")

        # Read the fee of the chosen type from the database (never from the form).
        cur.execute("SELECT fee FROM CASE_TYPE WHERE type_id = %s", (type_id,))
        case_type = cur.fetchone()
        if case_type is None:
            errors.append("Choose a case type.")
        # Optional PDFs. A file input left empty sends a file with no name.
        uploads = [u for u in request.files.getlist("documents") if u.filename]
        files = []
        if len(uploads) > MAX_FILES:
            errors.append(f"Attach at most {MAX_FILES} documents.")
        else:
            for upload in uploads:
                name, data, problem = check_pdf(upload)
                if problem:
                    errors.append(f"{upload.filename}: {problem}")
                else:
                    files.append((name, data))
        if errors:
            for message in errors:
                flash(message, "error")
            return form(400)

        # Step 1: the invoice, with a snapshot of today's fee.
        cur.execute(
            "INSERT INTO INVOICE (amount, status, issued_date) VALUES (%s, 'Due', CURDATE())",
            (case_type["fee"],),
        )
        invoice_id = cur.lastrowid
        # Step 2: the case, Pending, owned by the logged-in client and linked to that
        # invoice. attorney_id, partner_id and assigned_date are left NULL.
        cur.execute(
            "INSERT INTO `CASE` (title, description, status, filed_date, client_id, type_id, invoice_id) "
            "VALUES (%s, %s, 'Pending', CURDATE(), %s, %s, %s)",
            (title, description, session["user_id"], type_id, invoice_id),
        )
        case_id = cur.lastrowid
        for name, data in files:
            # Step 3: one row per attached PDF, in the same transaction.
            cur.execute(
                "INSERT INTO CASE_DOCUMENT (case_id, document_name, document_data) VALUES (%s, %s, %s)",
                (case_id, name, data),
            )
        cur.close()
        conn.commit()  # both rows or neither
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    flash("Your case was registered. Its invoice is under Invoices due.", "success")
    return redirect(url_for("cases.index"))


@bp.route("/<int:case_id>/feedback", methods=["GET", "POST"])
@client_required
def feedback(case_id):
    """Feature 13: the case's own client rates a Done case, once."""
    rating = request.form.get("rating", type=int)
    comment = request.form.get("comment", "").strip()
    status = 200
    conn = get_connection()
    try:
        cur = conn.cursor(dictionary=True)
        # The client's own case only. FOR UPDATE locks it, so two submissions at the
        # same moment wait for each other and the second one sees the first.
        cur.execute(
            "SELECT case_id, title, status FROM `CASE` WHERE case_id = %s AND client_id = %s FOR UPDATE",
            (case_id, session["user_id"]),
        )
        case = cur.fetchone()
        if case is None:
            abort(404)
        if case["status"] != "Done":
            flash("You can give feedback once the case is Done.", "error")
            return redirect(url_for("cases.index"))
        # Has this case already been rated? (FEEDBACK.case_id is also UNIQUE.)
        cur.execute("SELECT rating, `comment` FROM FEEDBACK WHERE case_id = %s", (case_id,))
        existing = cur.fetchone()

        if request.method == "POST":
            if existing:
                flash("You have already given feedback for this case. Thank you!", "info")
                return redirect(url_for("cases.feedback", case_id=case_id))
            if rating not in (1, 2, 3, 4, 5) or not comment or len(comment) > COMMENT_MAX:
                flash(f"Choose a rating from 1 to 5 and write a comment (up to {COMMENT_MAX} characters).", "error")
                status = 400
            else:
                # Save the feedback; the attorney is found later through CASE.attorney_id.
                cur.execute(
                    "INSERT INTO FEEDBACK (rating, `comment`, given_at, case_id) VALUES (%s, %s, NOW(), %s)",
                    (rating, comment, case_id),
                )
                conn.commit()
                flash("Thank you for your feedback.", "success")
                return redirect(url_for("cases.index"))
        cur.close()
    finally:
        conn.rollback()  # releases the lock; does nothing after a commit
        conn.close()
    return render_template("cases/feedback.html", case=case, existing=existing,
                           rating=rating, comment=comment), status


def visible_documents(cur, viewer, user_id):
    """{case_id: [documents]} for the cases this viewer may open (needs a dictionary cursor)."""
    # Names only, never the file data. A client gets their own cases, a General
    # Attorney the cases assigned to them, the Managing Partner all. Admin gets none.
    cur.execute(
        """
        SELECT cdoc.document_id, cdoc.case_id, cdoc.document_name
        FROM CASE_DOCUMENT cdoc
        JOIN `CASE` cas ON cas.case_id = cdoc.case_id
        WHERE %s = 'Managing Partner'
           OR (%s = 'client' AND cas.client_id = %s)
           OR (%s = 'General Attorney' AND cas.attorney_id = %s)
        ORDER BY cdoc.document_id
        """,
        (viewer, viewer, user_id, viewer, user_id),
    )
    found = {}
    for row in cur.fetchall():
        found.setdefault(row["case_id"], []).append(row)
    return found


@bp.route("/documents/<int:document_id>")
@login_required
def case_document(document_id):
    """Download one case document (404 unless the viewer may see that case)."""
    viewer = session.get("lawyer_type") or session.get("role")
    user_id = session["user_id"]
    conn = get_connection()
    try:
        cur = conn.cursor(dictionary=True)
        # The same visibility rule is part of the WHERE clause, so changing the ID
        # in the URL cannot open someone else's file.
        cur.execute(
            """
            SELECT cdoc.document_name, cdoc.document_data
            FROM CASE_DOCUMENT cdoc
            JOIN `CASE` cas ON cas.case_id = cdoc.case_id
            WHERE cdoc.document_id = %s
              AND (%s = 'Managing Partner'
                   OR (%s = 'client' AND cas.client_id = %s)
                   OR (%s = 'General Attorney' AND cas.attorney_id = %s))
            """,
            (document_id, viewer, viewer, user_id, viewer, user_id),
        )
        row = cur.fetchone()
        cur.close()
    finally:
        conn.close()
    if row is None:
        abort(404)
    return pdf_download(row["document_name"], row["document_data"])
