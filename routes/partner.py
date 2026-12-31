"""Managing Partner pages: home and Feature 5 (Case Assignment)."""
from datetime import datetime

from flask import Blueprint, abort, flash, redirect, render_template, request, session, url_for

from access import partner_required
from db import get_connection
from routes.consultations import clock
from leave_status import on_leave_today
from routes.cases import visible_documents

bp = Blueprint("partner", __name__, url_prefix="/partner")


@bp.route("/")
@partner_required
def home():
    """Home page for the Managing Partner role."""
    return render_template("partner/home.html")


def cover_consultations(cur, attorney_id, start_date, end_date):
    """Give each upcoming booking in the leave dates to a free colleague, or remove it.

    Returns one sentence per booking, so the Managing Partner knows whom to phone.
    """
    now = datetime.now()
    today = now.date().isoformat()
    # Bookings of this attorney inside the leave that have not started yet.
    cur.execute(
        "SELECT k.consultation_id, k.consult_date, k.start_time, k.end_time, k.client_id, "
        "c.company_name, c.contact_phone "
        "FROM CONSULTATION k JOIN CLIENT c ON c.user_id = k.client_id "
        "WHERE k.lawyer_id = %s AND k.consult_date BETWEEN %s AND %s "
        "AND (k.consult_date > %s OR (k.consult_date = %s AND k.start_time > %s)) FOR UPDATE",
        (attorney_id, start_date, end_date, today, today, now.strftime("%H:%M:%S")),
    )
    notes = []
    for booking_id, day, start, end, client_id, company, phone in cur.fetchall():
        day, start, end = str(day), clock(start), clock(end)
        # One General Attorney who is not on leave that day and not booked at that time.
        cur.execute(
            "SELECT g.user_id, u.name FROM GENERAL_ATTORNEY g JOIN `USER` u ON u.user_id = g.user_id "
            "WHERE g.user_id <> %s "
            "AND NOT EXISTS (SELECT 1 FROM LEAVE_REQUEST l WHERE l.attorney_id = g.user_id "
            "AND l.status = 'Approved' AND %s BETWEEN l.start_date AND l.end_date) "
            "AND NOT EXISTS (SELECT 1 FROM CONSULTATION k WHERE k.lawyer_id = g.user_id "
            "AND k.consult_date = %s AND k.start_time < %s AND k.end_time > %s) "
            "ORDER BY g.user_id LIMIT 1 FOR UPDATE",
            (attorney_id, day, day, end, start),
        )
        colleague = cur.fetchone()
        # Remove the old booking.
        cur.execute("DELETE FROM CONSULTATION WHERE consultation_id = %s", (booking_id,))
        when = f"{company} ({phone}) on {day} at {start[:5]}"
        if colleague:
            # Same time with the colleague; the new ID makes it show as a new booking for them.
            cur.execute(
                "INSERT INTO CONSULTATION (consult_date, start_time, end_time, client_id, lawyer_id) "
                "VALUES (%s, %s, %s, %s, %s)",
                (day, start, end, client_id, colleague[0]),
            )
            notes.append(f"{when} moved to {colleague[1]}.")
        else:
            notes.append(f"{when} was cancelled because no colleague is free.")
    return notes


def reassign_case(cur, case_id, new_id, partner_id):
    """Move one Ongoing case to another free General Attorney. True if it moved."""
    # Lock the new attorney so their leave cannot be approved in the middle of this.
    cur.execute("SELECT user_id FROM GENERAL_ATTORNEY WHERE user_id = %s FOR UPDATE", (new_id,))
    cur.fetchall()
    # Guarded UPDATE: the case must be Ongoing, the attorney must be a different one
    # and must have no approved leave that is current or coming up.
    cur.execute(
        """
        UPDATE `CASE`
        SET attorney_id = %s, partner_id = %s, assigned_date = CURDATE()
        WHERE case_id = %s AND status = 'Ongoing' AND attorney_id <> %s
          AND EXISTS (SELECT 1 FROM GENERAL_ATTORNEY WHERE user_id = %s)
          AND NOT EXISTS (SELECT 1 FROM LEAVE_REQUEST WHERE attorney_id = %s
                          AND status = 'Approved' AND end_date >= CURDATE())
        """,
        (new_id, partner_id, case_id, new_id, new_id, new_id),
    )
    return cur.rowcount == 1


@bp.route("/cases/<int:case_id>/reassign", methods=["POST"])
@partner_required
def reassign(case_id):
    """The Managing Partner moves an Ongoing case to another attorney at any time."""
    new_id = request.form.get("attorney_id", type=int)
    conn = get_connection()
    try:
        cur = conn.cursor()
        moved = reassign_case(cur, case_id, new_id, session["user_id"])
        cur.close()
        conn.commit()
    finally:
        conn.rollback()
        conn.close()
    if moved:
        flash("Case reassigned.", "success")
    else:
        flash("Not reassigned. Choose a different attorney with no approved leave ahead.", "error")
    return redirect(url_for("partner.cases"))


# The reasons a firm can give for turning a case down.
DECLINE_REASONS = ("Conflict of interest", "Outside our expertise", "No attorney available",
                   "Unlawful or unethical request", "Not enough legal merit")


@bp.route("/cases/<int:case_id>/decline", methods=["POST"])
@partner_required
def decline(case_id):
    """Decline a Pending case with a reason, and settle its invoice."""
    category = request.form.get("category", "")
    details = request.form.get("details", "").strip()
    if category not in DECLINE_REASONS or not details or len(details) > 400:
        flash("Choose a reason and explain it (up to 400 characters).", "error")
        return redirect(url_for("partner.cases"))
    conn = get_connection()
    try:
        cur = conn.cursor()
        # Lock the case and its invoice so no payment can change in the middle.
        cur.execute(
            "SELECT i.invoice_id, i.status FROM `CASE` c JOIN INVOICE i ON i.invoice_id = c.invoice_id "
            "WHERE c.case_id = %s AND c.status = 'Pending' FOR UPDATE",
            (case_id,),
        )
        invoice = cur.fetchone()
        if invoice is None:
            flash("Only a Pending case can be declined.", "error")
            return redirect(url_for("partner.cases"))
        # Is there a payment the Admin has not checked yet?
        cur.execute("SELECT payment_id FROM PAYMENT WHERE invoice_id = %s AND admin_id IS NULL FOR UPDATE",
                    (invoice[0],))
        if cur.fetchall():
            flash("A payment for this case is waiting for the Admin. It must be verified or rejected first.", "error")
            return redirect(url_for("partner.cases"))
        # Decline: record who declined and why. No attorney is assigned.
        cur.execute(
            "UPDATE `CASE` SET status = 'Declined', partner_id = %s, decline_reason = %s "
            "WHERE case_id = %s AND status = 'Pending'",
            (session["user_id"], f"{category}: {details}", case_id),
        )
        # An unpaid invoice is cancelled; a paid one is marked for refund.
        settled = "Refunded" if invoice[1] == "Paid" else "Cancelled"
        # Cancel or mark for refund the invoice of this case.
        cur.execute("UPDATE INVOICE SET status = %s WHERE invoice_id = %s", (settled, invoice[0]))
        conn.commit()
    finally:
        conn.rollback()
        conn.close()
    flash("Case declined." + (" The client's payment must be refunded." if settled == "Refunded" else ""), "success")
    return redirect(url_for("partner.cases"))


@bp.route("/cases")
@partner_required
def cases():
    """List Pending cases with a dropdown of General Attorneys."""
    conn = get_connection()
    try:
        cur = conn.cursor(dictionary=True)
        # Pending cases, oldest first, with client company, type and payment status.
        cur.execute(
            """
            SELECT c.case_id, c.title, c.description, c.filed_date, cl.company_name,
                   t.type_name, i.status AS payment_status
            FROM `CASE` c
            JOIN CLIENT cl ON cl.user_id = c.client_id
            JOIN CASE_TYPE t ON t.type_id = c.type_id
            JOIN INVOICE i ON i.invoice_id = c.invoice_id
            WHERE c.status = 'Pending'
            ORDER BY c.filed_date, c.case_id
            """
        )
        pending = cur.fetchall()
        # Every General Attorney (the name comes from USER).
        cur.execute(
            "SELECT g.user_id, u.name FROM GENERAL_ATTORNEY g "
            "JOIN `USER` u ON u.user_id = g.user_id ORDER BY u.name"
        )
        attorneys = cur.fetchall()
        # Approved leave that has not ended yet, shown next to each name.
        cur.execute(
            "SELECT attorney_id, start_date, end_date FROM LEAVE_REQUEST "
            "WHERE status = 'Approved' AND end_date >= CURDATE() ORDER BY start_date DESC"
        )
        away = {r["attorney_id"]: f"leave {r['start_date']} to {r['end_date']}" for r in cur.fetchall()}
        for a in attorneys:
            a["leave"] = away.get(a["user_id"])
        # Ongoing cases with their current attorney, for reassignment.
        cur.execute(
            "SELECT c.case_id, c.title, c.attorney_id, u.name AS attorney_name "
            "FROM `CASE` c JOIN `USER` u ON u.user_id = c.attorney_id "
            "WHERE c.status = 'Ongoing' ORDER BY c.case_id"
        )
        ongoing = cur.fetchall()
        away_today = on_leave_today(cur)
        documents = visible_documents(cur, "Managing Partner", session["user_id"])
        cur.close()
    finally:
        conn.close()
    return render_template("partner/cases.html", cases=pending, attorneys=attorneys, documents=documents,
                           ongoing=ongoing, decline_reasons=DECLINE_REASONS, away_today=away_today)


@bp.route("/cases/<int:case_id>/assign", methods=["POST"])
@partner_required
def assign(case_id):
    """Assign a Pending case to a General Attorney."""
    attorney_id = request.form.get("attorney_id", type=int)
    conn = get_connection()
    try:
        cur = conn.cursor()
        # Lock the attorney so their leave cannot be approved in the middle of this.
        cur.execute("SELECT user_id FROM GENERAL_ATTORNEY WHERE user_id = %s FOR UPDATE", (attorney_id,))
        cur.fetchall()
        # One guarded UPDATE: all four columns change together (the CHECK on CASE
        # requires it). It matches only a Pending case and a real General Attorney,
        # so a second assignment changes 0 rows. Payment status is not checked.
        cur.execute(
            """
            UPDATE `CASE`
            SET attorney_id = %s, partner_id = %s, assigned_date = CURDATE(), status = 'Ongoing'
            WHERE case_id = %s AND status = 'Pending'
              AND EXISTS (SELECT 1 FROM GENERAL_ATTORNEY WHERE user_id = %s)
              AND NOT EXISTS (SELECT 1 FROM LEAVE_REQUEST WHERE attorney_id = %s AND status = 'Approved'
                              AND end_date >= CURDATE())
            """,
            (attorney_id, session["user_id"], case_id, attorney_id, attorney_id),
        )
        assigned = cur.rowcount == 1
        cur.close()
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    if assigned:
        flash("Case assigned.", "success")
    else:
        flash("Not assigned. Choose an attorney with no approved leave ahead and a case that is still Pending.", "error")
    return redirect(url_for("partner.cases"))


@bp.route("/feedback")
@partner_required
def feedback():
    """Feature 13: client feedback per attorney, visible to the Managing Partner only."""
    conn = get_connection()
    try:
        cur = conn.cursor(dictionary=True)
        # Average rating and number of reviews for each attorney. FEEDBACK has no
        # attorney column, so it is joined to CASE to find who handled the case.
        cur.execute(
            """
            SELECT c.attorney_id, u.name AS attorney_name, AVG(f.rating) AS average, COUNT(*) AS total
            FROM FEEDBACK f
            JOIN `CASE` c ON c.case_id = f.case_id
            JOIN `USER` u ON u.user_id = c.attorney_id
            GROUP BY c.attorney_id, u.name
            ORDER BY average DESC
            """
        )
        summary = cur.fetchall()
        # Every review with its case, client company and attorney, newest first.
        cur.execute(
            """
            SELECT u.name AS attorney_name, c.title, cl.company_name,
                   f.rating, f.`comment`, f.given_at
            FROM FEEDBACK f
            JOIN `CASE` c ON c.case_id = f.case_id
            JOIN CLIENT cl ON cl.user_id = c.client_id
            JOIN `USER` u ON u.user_id = c.attorney_id
            ORDER BY f.given_at DESC
            """
        )
        reviews = cur.fetchall()
        away = on_leave_today(cur)
        cur.close()
    finally:
        conn.close()
    return render_template("partner/feedback.html", summary=summary, reviews=reviews, away=away)


@bp.route("/leave")
@partner_required
def leave():
    """Feature 9: the Pending leave requests."""
    conn = get_connection()
    try:
        cur = conn.cursor(dictionary=True)
        # Pending requests with the attorney's name, earliest start date first.
        cur.execute(
            "SELECT l.leave_id, l.start_date, l.end_date, l.attorney_id, u.name AS attorney_name "
            "FROM LEAVE_REQUEST l JOIN `USER` u ON u.user_id = l.attorney_id "
            "WHERE l.status = 'Pending' ORDER BY l.start_date, l.leave_id"
        )
        pending = cur.fetchall()
        # The reasons belonging to those Pending requests.
        cur.execute(
            "SELECT r.leave_id, r.reason FROM LEAVE_REASONS r "
            "JOIN LEAVE_REQUEST l ON l.leave_id = r.leave_id WHERE l.status = 'Pending'"
        )
        rows = cur.fetchall()
        # Ongoing cases of the attorneys who have a Pending request.
        cur.execute(
            "SELECT DISTINCT c.case_id, c.title, c.attorney_id FROM `CASE` c "
            "JOIN LEAVE_REQUEST l ON l.attorney_id = c.attorney_id "
            "WHERE c.status = 'Ongoing' AND l.status = 'Pending'"
        )
        cases = cur.fetchall()
        # Attorneys free to take over (no current or upcoming approved leave).
        cur.execute(
            "SELECT g.user_id, u.name FROM GENERAL_ATTORNEY g JOIN `USER` u ON u.user_id = g.user_id "
            "WHERE NOT EXISTS (SELECT 1 FROM LEAVE_REQUEST l WHERE l.attorney_id = g.user_id "
            "AND l.status = 'Approved' AND l.end_date >= CURDATE()) ORDER BY u.name"
        )
        free = cur.fetchall()
        cur.close()
    finally:
        conn.close()
    for item in pending:
        item["reasons"] = [r["reason"] for r in rows if r["leave_id"] == item["leave_id"]]
        item["cases"] = [c for c in cases if c["attorney_id"] == item["attorney_id"]]
    return render_template("partner/leave.html", requests=pending, free=free)


@bp.route("/leave/<int:leave_id>/decide", methods=["POST"])
@partner_required
def decide_leave(leave_id):
    """Feature 9: approve or reject one Pending request."""
    # The new status is chosen from a fixed list, never taken from the form as text.
    new_status = {"approve": "Approved", "reject": "Rejected"}.get(request.form.get("action"))
    if new_status is None:
        abort(400)
    # A rejection must say why; an approval stores no reason.
    reason = None
    if new_status == "Rejected":
        reason = request.form.get("rejection_reason", "").strip()
        if not reason or len(reason) > 500:
            flash("Write why you are rejecting it (up to 500 characters).", "error")
            return redirect(url_for("partner.leave"))
    conn = get_connection()
    try:
        cur = conn.cursor()
        notes = []
        if new_status == "Approved":
            # Which attorney and dates? Lock the request, then the attorney, so no
            # booking can slip in while we check.
            cur.execute(
                "SELECT attorney_id, start_date, end_date FROM LEAVE_REQUEST WHERE leave_id = %s FOR UPDATE",
                (leave_id,),
            )
            request_row = cur.fetchone()
            if request_row:
                # Same lock that booking takes.
                cur.execute("SELECT user_id FROM GENERAL_ATTORNEY WHERE user_id = %s FOR UPDATE", (request_row[0],))
                cur.fetchone()
                notes = cover_consultations(cur, *request_row)
                # Every Ongoing case of this attorney must get a new attorney.
                cur.execute(
                    "SELECT case_id FROM `CASE` WHERE attorney_id = %s AND status = 'Ongoing' FOR UPDATE",
                    (request_row[0],),
                )
                for (case_id,) in cur.fetchall():
                    new_id = request.form.get(f"case_{case_id}", type=int)
                    if not reassign_case(cur, case_id, new_id, session["user_id"]):
                        conn.rollback()  # no case moves unless all of them can
                        flash("Not approved: choose an available attorney for every Ongoing case.", "error")
                        return redirect(url_for("partner.leave"))
        # Guarded UPDATE: status and partner_id change together (CHECK requires it),
        # and only while the request is still Pending.
        cur.execute(
            "UPDATE LEAVE_REQUEST SET status = %s, partner_id = %s, rejection_reason = %s "
            "WHERE leave_id = %s AND status = 'Pending'",
            (new_status, session["user_id"], reason, leave_id),
        )
        decided = cur.rowcount == 1
        cur.close()
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    if decided:
        flash(f"Leave request {new_status.lower()}.", "success")
        for note in notes:
            flash(note + " Please phone the client.", "info")
    else:
        flash("That request has already been decided.", "error")
    return redirect(url_for("partner.leave"))
