"""General Attorney pages.

Feature 7: Doc Review Execution. The attorney sees Pending doc reviews whose
invoice has been verified as Paid, accepts one, downloads and reads the client's PDF and submits
feedback.
Also mark-case-Done and Feature 8 (leave application).
"""
from datetime import date

from flask import Blueprint, abort, flash, redirect, render_template, request, session, url_for

from access import attorney_required
from db import get_connection
from text_keys import same_key
from documents import pdf_download

bp = Blueprint("attorney", __name__, url_prefix="/attorney")

FEEDBACK_MAX = 10_000  # DOC_REVIEW.feedback is TEXT (65,535 bytes); 10,000 characters always fits


@bp.route("/")
@attorney_required
def home():
    """Home page for the General Attorney role."""
    return render_template("attorney/home.html")


@bp.route("/reviews")
@attorney_required
def reviews():
    """List the paid Pending reviews anyone can accept, and the reviews this attorney took."""
    conn = get_connection()
    try:
        cur = conn.cursor(dictionary=True)
        # Available reviews: Pending AND the invoice is Paid (join on INVOICE).
        # Pending reviews whose payment is not verified yet never appear here.
        cur.execute(
            """
            SELECT rev.review_id, rev.title, rev.submitted_at, cli.company_name
            FROM DOC_REVIEW rev
            JOIN INVOICE inv ON inv.invoice_id = rev.invoice_id
            JOIN CLIENT cli ON cli.user_id = rev.client_id
            WHERE rev.status = 'Pending' AND inv.status = 'Paid'
            ORDER BY rev.submitted_at, rev.review_id
            """
        )
        available = cur.fetchall()
        # Reviews this attorney accepted: In Review first, then Completed.
        cur.execute(
            """
            SELECT rev.review_id, rev.title, rev.status, rev.submitted_at, rev.completed_at, cli.company_name
            FROM DOC_REVIEW rev
            JOIN CLIENT cli ON cli.user_id = rev.client_id
            WHERE rev.attorney_id = %s
            ORDER BY (rev.status = 'Completed'), rev.submitted_at, rev.review_id
            """,
            (session["user_id"],),
        )
        mine = cur.fetchall()
        cur.close()
    finally:
        conn.close()
    return render_template("attorney/reviews.html", available=available, mine=mine)


@bp.route("/reviews/<int:review_id>")
@attorney_required
def review(review_id):
    """Show one review: a paid Pending one (to decide) or one this attorney took."""
    conn = get_connection()
    try:
        cur = conn.cursor(dictionary=True)
        # Visibility rule in one WHERE: (Pending and Paid) OR assigned to me.
        # Anything else (unpaid, or another attorney's) is treated as not found.
        cur.execute(
            """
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
            """,
            (review_id, session["user_id"]),
        )
        found = cur.fetchone()
        cur.close()
    finally:
        conn.close()
    if found is None:
        abort(404)
    return render_template("attorney/review.html", r=found)


@bp.route("/reviews/<int:review_id>/document")
@attorney_required
def document(review_id):
    """Download the client's PDF. Same visibility rule as the review page."""
    conn = get_connection()
    try:
        cur = conn.cursor(dictionary=True)
        # Only a paid Pending review, or one assigned to this attorney, can be downloaded.
        cur.execute(
            """
            SELECT rev.document_name, rev.document_data
            FROM DOC_REVIEW rev
            JOIN INVOICE inv ON inv.invoice_id = rev.invoice_id
            WHERE rev.review_id = %s
              AND ((rev.status = 'Pending' AND inv.status = 'Paid') OR rev.attorney_id = %s)
            """,
            (review_id, session["user_id"]),
        )
        row = cur.fetchone()
        cur.close()
    finally:
        conn.close()
    if row is None:
        abort(404)
    return pdf_download(row["document_name"], row["document_data"])


@bp.route("/reviews/<int:review_id>/accept", methods=["POST"])
@attorney_required
def accept(review_id):
    """Accept a paid Pending review: it becomes In Review and is assigned to this attorney."""
    conn = get_connection()
    try:
        cur = conn.cursor()
        # Lock my own row first: leave approval takes the same lock, so my leave
        # cannot be approved in the middle of this.
        cur.execute("SELECT user_id FROM GENERAL_ATTORNEY WHERE user_id = %s FOR UPDATE", (session["user_id"],))
        cur.fetchone()
        # Am I on approved leave today?
        cur.execute(
            "SELECT leave_id FROM LEAVE_REQUEST WHERE attorney_id = %s AND status = 'Approved' "
            "AND CURDATE() BETWEEN start_date AND end_date",
            (session["user_id"],),
        )
        if cur.fetchall():
            conn.rollback()
            flash("You are on approved leave today, so you cannot accept a review.", "error")
            return redirect(url_for("attorney.reviews"))
        # Atomic check-and-set: only a review that is STILL Pending and whose invoice
        # is Paid (subquery) is taken, so two attorneys cannot both accept it.
        # status and attorney_id change together, as the CHECK on DOC_REVIEW requires.
        cur.execute(
            """
            UPDATE DOC_REVIEW
            SET status = 'In Review', attorney_id = %s
            WHERE review_id = %s
              AND status = 'Pending'
              AND invoice_id IN (SELECT invoice_id FROM INVOICE WHERE status = 'Paid')
            """,
            (session["user_id"], review_id),
        )
        accepted = cur.rowcount == 1
        cur.close()
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    if not accepted:
        flash("That review is no longer available.", "error")
        return redirect(url_for("attorney.reviews"))
    flash("Review accepted. Read the document and submit your feedback.", "success")
    return redirect(url_for("attorney.review", review_id=review_id))


@bp.route("/reviews/<int:review_id>/complete", methods=["POST"])
@attorney_required
def complete(review_id):
    """Submit feedback: the review becomes Completed with feedback and completion time."""
    feedback = request.form.get("feedback", "").strip()
    if not feedback:
        flash("Please write your feedback before submitting.", "error")
        return redirect(url_for("attorney.review", review_id=review_id)), 303
    if len(feedback) > FEEDBACK_MAX:
        flash(f"Feedback can be at most {FEEDBACK_MAX:,} characters.", "error")
        return redirect(url_for("attorney.review", review_id=review_id)), 303

    conn = get_connection()
    try:
        cur = conn.cursor()
        # Only the attorney who accepted it, and only while it is In Review.
        # status, feedback and completed_at are set in ONE statement because the
        # CHECK on DOC_REVIEW requires all three together for a Completed review.
        cur.execute(
            """
            UPDATE DOC_REVIEW
            SET status = 'Completed', feedback = %s, completed_at = NOW()
            WHERE review_id = %s AND attorney_id = %s AND status = 'In Review'
            """,
            (feedback, review_id, session["user_id"]),
        )
        completed = cur.rowcount == 1
        cur.close()
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    if not completed:
        flash("This review cannot be completed (it is not in review under your name).", "error")
        return redirect(url_for("attorney.reviews"))
    flash("Feedback submitted. The review is now Completed.", "success")
    return redirect(url_for("attorney.reviews"))


@bp.route("/cases/<int:case_id>/done", methods=["POST"])
@attorney_required
def mark_done(case_id):
    """Mark one of the logged-in attorney's Ongoing cases as Done."""
    conn = get_connection()
    try:
        cur = conn.cursor()
        # Guarded UPDATE: changes a row only if the case is assigned to this attorney
        # AND is still Ongoing. Otherwise 0 rows change.
        cur.execute(
            "UPDATE `CASE` SET status = 'Done' "
            "WHERE case_id = %s AND attorney_id = %s AND status = 'Ongoing' "
            "AND EXISTS (SELECT 1 FROM INVOICE inv WHERE inv.invoice_id = `CASE`.invoice_id AND inv.status = 'Paid')",
            (case_id, session["user_id"]),
        )
        done = cur.rowcount == 1
        cur.close()
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    if done:
        flash("Case marked as Done.", "success")
    else:
        flash("Only your own Ongoing case can be marked Done, and only after its invoice is Paid.", "error")
    return redirect(url_for("dashboard.index"))


@bp.route("/leave", methods=["GET", "POST"])
@attorney_required
def leave():
    """Feature 8: apply for leave and see my own requests."""
    start = request.form.get("start_date", "")
    end = request.form.get("end_date", "")
    reasons = [r.strip() for r in request.form.getlist("reason") if r.strip()]
    status = 200

    if request.method == "POST":
        errors = []
        try:
            start_date, end_date = date.fromisoformat(start), date.fromisoformat(end)
            if start_date < date.today():
                errors.append("Leave cannot start in the past.")
            if end_date < start_date:
                errors.append("The end date cannot be before the start date.")
        except ValueError:
            errors.append("Enter a valid start date and end date.")
        if not reasons:
            errors.append("Give at least one reason.")
        if any(len(r) > 255 for r in reasons):
            errors.append("A reason can be at most 255 characters.")
        if len({same_key(r) for r in reasons}) != len(reasons):
            errors.append("Each reason must be different.")

        if not errors:
            conn = get_connection()
            try:
                cur = conn.cursor()
                # Lock my row so two requests cannot both pass the overlap check.
                cur.execute("SELECT user_id FROM GENERAL_ATTORNEY WHERE user_id = %s FOR UPDATE",
                            (session["user_id"],))
                cur.fetchone()
                # Do I already have a Pending or Approved request covering any of these days?
                cur.execute(
                    "SELECT leave_id FROM LEAVE_REQUEST WHERE attorney_id = %s AND status <> 'Rejected' "
                    "AND start_date <= %s AND end_date >= %s",
                    (session["user_id"], end, start),
                )
                if cur.fetchall():
                    conn.rollback()
                    flash("You already have a leave request covering those dates.", "error")
                    return redirect(url_for("attorney.leave"))
                # Step 1: the request itself, Pending, with partner_id left NULL.
                cur.execute(
                    "INSERT INTO LEAVE_REQUEST (start_date, end_date, status, attorney_id) "
                    "VALUES (%s, %s, 'Pending', %s)",
                    (start, end, session["user_id"]),
                )
                leave_id = cur.lastrowid
                for reason in reasons:
                    # Step 2: one row per reason (multivalued attribute, its own table).
                    cur.execute(
                        "INSERT INTO LEAVE_REASONS (leave_id, reason) VALUES (%s, %s)",
                        (leave_id, reason),
                    )
                cur.close()
                conn.commit()  # the request and all its reasons, or nothing
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()
            flash("Leave request submitted.", "success")
            return redirect(url_for("attorney.leave"))
        for message in errors:
            flash(message, "error")
        status = 400

    conn = get_connection()
    try:
        cur = conn.cursor(dictionary=True)
        # Only my own requests, newest first.
        cur.execute(
            "SELECT leave_id, start_date, end_date, status, rejection_reason FROM LEAVE_REQUEST "
            "WHERE attorney_id = %s ORDER BY leave_id DESC",
            (session["user_id"],),
        )
        requests_ = cur.fetchall()
        # The reasons of my own requests only (joined to filter by attorney).
        cur.execute(
            "SELECT lrsn.leave_id, lrsn.reason FROM LEAVE_REASONS lrsn "
            "JOIN LEAVE_REQUEST lreq ON lreq.leave_id = lrsn.leave_id WHERE lreq.attorney_id = %s",
            (session["user_id"],),
        )
        rows = cur.fetchall()
        cur.close()
    finally:
        conn.close()
    for item in requests_:
        item["reasons"] = [r["reason"] for r in rows if r["leave_id"] == item["leave_id"]]
    return render_template("attorney/leave.html", requests=requests_, start=start,
                           end=end, reasons=reasons), status
