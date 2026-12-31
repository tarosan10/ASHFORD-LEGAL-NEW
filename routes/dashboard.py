"""Feature 10: Master Case Dashboard (all roles, each sees only what it may)."""
from flask import Blueprint, render_template, session

from access import login_required
from db import get_connection
from leave_status import on_leave_today
from routes.cases import visible_documents

bp = Blueprint("dashboard", __name__, url_prefix="/dashboard")


@bp.route("/")
@login_required
def index():
    """Cases with client, attorney, case status and payment status."""
    # 'admin', 'client', 'General Attorney' or 'Managing Partner'
    viewer = session.get("lawyer_type") or session.get("role")
    user_id = session["user_id"]
    conn = get_connection()
    try:
        cur = conn.cursor(dictionary=True)
        # One row per case. CLIENT, USER (client's name) and INVOICE always exist, so
        # JOIN. A Pending case has no attorney, so LEFT JOIN keeps it in the list.
        # The WHERE clause limits rows by role: Admin and Managing Partner see all,
        # a client sees their own cases, a General Attorney the cases they handle.
        # LAWYER is not joined, so salary is never read.
        cur.execute(
            """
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
            """,
            (viewer, viewer, user_id, viewer, user_id),
        )
        cases = cur.fetchall()
        documents = visible_documents(cur, viewer, user_id)
        away = on_leave_today(cur) if viewer in ("admin", "Managing Partner") else {}
        cur.close()
    finally:
        conn.close()
    return render_template("dashboard/index.html", cases=cases, documents=documents, away=away, viewer=viewer, user_id=user_id)
