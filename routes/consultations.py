"""Feature 11: Consultation Scheduler (free of charge).

Clients pick from a list of fixed one-hour slots, like course registration. The slots
are generated here; a slot is "Booked" when a CONSULTATION row overlaps it.
"""
from datetime import date, datetime, timedelta

from flask import Blueprint, abort, flash, make_response, redirect, render_template, request, session, url_for

from access import login_required
from db import get_connection

bp = Blueprint("consultations", __name__, url_prefix="/consultations")

# Office hours: one-hour slots with a 13:00 lunch break, Sunday to Thursday.
SLOT_STARTS = (10, 11, 12, 14, 15, 16)
OFF_DAYS = (4, 5)     # date.weekday(): Friday, Saturday
DAYS_SHOWN = 7        # working days open for booking


def upcoming_slots(now=None):
    """[(date, 'HH:00:00' start, 'HH:00:00' end)] that have not started yet."""
    now = now or datetime.now()
    day, days, slots = now.date(), 0, []
    while days < DAYS_SHOWN:
        if day.weekday() not in OFF_DAYS:
            today_slots = [(day, f"{h:02d}:00:00", f"{h + 1:02d}:00:00") for h in SLOT_STARTS
                           if datetime(day.year, day.month, day.day, h) > now]
            if today_slots:
                slots += today_slots
                days += 1
        day += timedelta(days=1)
    return slots


def clock(value):
    """A TIME value as HH:MM:SS (the MySQL driver returns TIME as a timedelta)."""
    if isinstance(value, timedelta):
        seconds = int(value.total_seconds())
        return f"{seconds // 3600:02d}:{seconds % 3600 // 60:02d}:00"
    return str(value)[:8]


def seen_cookie():
    return f"seen_consultation_{session['user_id']}"


def new_booking_count():
    """Upcoming bookings a lawyer has not opened yet (shown as the notification)."""
    if session.get("role") != "lawyer":
        return 0
    seen = request.cookies.get(seen_cookie(), 0, type=int)
    conn = get_connection()
    try:
        cur = conn.cursor()
        # Bookings for this lawyer newer than the last one they have looked at.
        cur.execute(
            "SELECT COUNT(*) FROM CONSULTATION "
            "WHERE lawyer_id = %s AND consultation_id > %s AND consult_date >= %s",
            (session["user_id"], seen, date.today().isoformat()),
        )
        count = cur.fetchone()[0]
        cur.close()
    finally:
        conn.close()
    return count


@bp.app_context_processor
def inject_notification():
    return {"new_booking_count": new_booking_count}


@bp.route("/")
@login_required
def index():
    """The slot list for every General Attorney, and the viewer's own consultations."""
    role, user_id = session.get("role"), session["user_id"]
    conn = get_connection()
    try:
        cur = conn.cursor(dictionary=True)
        # Only General Attorneys can be booked; the Managing Partner is not listed.
        cur.execute(
            "SELECT gatt.user_id, att_user.name FROM GENERAL_ATTORNEY gatt "
            "JOIN `USER` att_user ON att_user.user_id = gatt.user_id ORDER BY att_user.name"
        )
        lawyers = cur.fetchall()
        today = date.today().isoformat()
        # Every booking from today on. They decide which slots are taken.
        cur.execute(
            "SELECT lawyer_id, consult_date, start_time, end_time, client_id FROM CONSULTATION "
            "WHERE consult_date >= %s",
            (today,),
        )
        taken = cur.fetchall()
        # Approved leave that has not ended yet.
        cur.execute(
            "SELECT attorney_id, start_date, end_date FROM LEAVE_REQUEST "
            "WHERE status = 'Approved' AND end_date >= %s",
            (today,),
        )
        leave = cur.fetchall()
        # My consultations only, with the client's name and company.
        cur.execute(
            """
            SELECT cons.consultation_id, cons.consult_date, cons.start_time, cons.end_time,
                   law_user.name AS lawyer_name, cli_user.name AS client_name, cli.company_name
            FROM CONSULTATION cons
            JOIN `USER` law_user ON law_user.user_id = cons.lawyer_id
            JOIN CLIENT cli ON cli.user_id = cons.client_id
            JOIN `USER` cli_user ON cli_user.user_id = cli.user_id
            WHERE (%s = 'client' AND cons.client_id = %s)
               OR (%s = 'lawyer' AND cons.lawyer_id = %s)
            ORDER BY cons.consult_date, cons.start_time
            """,
            (role, user_id, role, user_id),
        )
        mine = cur.fetchall()
        cur.close()
    finally:
        conn.close()

    days = {}  # "Sun 27 Dec" -> one row per time and attorney
    for day, start, end in upcoming_slots():
        for lawyer in lawyers:
            uid = lawyer["user_id"]
            owner = next((t["client_id"] for t in taken
                          if t["lawyer_id"] == uid and str(t["consult_date"]) == day.isoformat()
                          and clock(t["start_time"]) < end and clock(t["end_time"]) > start), None)
            away = any(l["attorney_id"] == uid
                       and str(l["start_date"]) <= day.isoformat() <= str(l["end_date"]) for l in leave)
            days.setdefault(day.strftime("%a %d %b"), []).append({
                "date": day.isoformat(), "start": start[:5], "end": end[:5], "lawyer_id": uid,
                "name": lawyer["name"], "away": away, "booked": owner is not None,
                "by_me": role == "client" and owner == user_id})

    seen = request.cookies.get(seen_cookie(), 0, type=int)
    for row in mine:
        row["start_time"], row["end_time"] = clock(row["start_time"])[:5], clock(row["end_time"])[:5]
        row["is_new"] = role == "lawyer" and row["consultation_id"] > seen
        row["can_cancel"] = role == "client" and (str(row["consult_date"]), row["start_time"]) > (
            date.today().isoformat(), datetime.now().strftime("%H:%M"))
        row["past"] = str(row["consult_date"]) < date.today().isoformat()

    response = make_response(render_template(
        "consultations/index.html", days=days,
        consultations=mine, role=role, seen_now=True))
    if role == "lawyer" and mine:  # opening this page marks the bookings as seen
        response.set_cookie(seen_cookie(), str(max(r["consultation_id"] for r in mine)),
                            max_age=365 * 24 * 3600, httponly=True, samesite="Lax")
    return response


@bp.route("/book", methods=["POST"])
@login_required
def book():
    """A client books one listed slot."""
    if session.get("role") != "client":
        abort(403)
    lawyer_id = request.form.get("lawyer_id", type=int)
    wanted = (request.form.get("consult_date", ""), request.form.get("start_time", ""))
    # Only a slot from the generated list is accepted; the end time is never taken from the form.
    slot = next(((d, s, e) for d, s, e in upcoming_slots() if (d.isoformat(), s[:5]) == wanted), None)
    error = None if slot else "That slot is not open for booking."

    if slot:
        day, start, end = slot
        conn = get_connection()
        try:
            cur = conn.cursor()
            # Lock my own CLIENT row too, so two of my bookings cannot run at once.
            cur.execute("SELECT user_id FROM CLIENT WHERE user_id = %s FOR UPDATE", (session["user_id"],))
            cur.fetchone()
            # Step 1: lock this attorney's row (a Managing Partner is not in this table). A second booking for the same lawyer
            # waits here until this transaction commits or rolls back.
            cur.execute("SELECT user_id FROM GENERAL_ATTORNEY WHERE user_id = %s FOR UPDATE", (lawyer_id,))
            if cur.fetchone() is None:
                error = "Choose a General Attorney."
            else:
                # Step 2: is anything already booked over this slot?
                cur.execute(
                    "SELECT consultation_id FROM CONSULTATION "
                    "WHERE lawyer_id = %s AND consult_date = %s AND start_time < %s AND end_time > %s",
                    (lawyer_id, day.isoformat(), end, start),
                )
                taken = cur.fetchall()
                # Is the attorney on approved leave that day?
                cur.execute(
                    "SELECT leave_id FROM LEAVE_REQUEST WHERE attorney_id = %s AND status = 'Approved' "
                    "AND %s BETWEEN start_date AND end_date",
                    (lawyer_id, day.isoformat()),
                )
                away = cur.fetchall()
                # Do I already have a consultation at this time with anyone?
                cur.execute(
                    "SELECT consultation_id FROM CONSULTATION "
                    "WHERE client_id = %s AND consult_date = %s AND start_time < %s AND end_time > %s",
                    (session["user_id"], day.isoformat(), end, start),
                )
                clash = cur.fetchall()
                if taken:
                    error = "Sorry, that slot has just been booked."
                elif away:
                    error = "That attorney is not available that day."
                elif clash:
                    error = "You already have a consultation at that time."
                else:
                    # Step 3: insert while still holding the lock.
                    cur.execute(
                        "INSERT INTO CONSULTATION (consult_date, start_time, end_time, client_id, lawyer_id) "
                        "VALUES (%s, %s, %s, %s, %s)",
                        (day.isoformat(), start, end, session["user_id"], lawyer_id),
                    )
                    conn.commit()
        finally:
            conn.rollback()  # releases the lock; does nothing after a commit
            conn.close()

    flash(error or "Consultation booked.", "error" if error else "success")
    return redirect(url_for("consultations.index"))


@bp.route("/<int:consultation_id>/cancel", methods=["POST"])
@login_required
def cancel(consultation_id):
    """A client cancels their own upcoming consultation; the slot opens again."""
    if session.get("role") != "client":
        abort(403)
    today, now = date.today().isoformat(), datetime.now().strftime("%H:%M:%S")
    conn = get_connection()
    try:
        cur = conn.cursor()
        # Guarded DELETE: only my own booking, and only if it has not started yet.
        cur.execute(
            "DELETE FROM CONSULTATION WHERE consultation_id = %s AND client_id = %s "
            "AND (consult_date > %s OR (consult_date = %s AND start_time > %s))",
            (consultation_id, session["user_id"], today, today, now),
        )
        cancelled = cur.rowcount == 1
        cur.close()
        conn.commit()
    finally:
        conn.rollback()
        conn.close()
    flash("Consultation cancelled." if cancelled else "That consultation cannot be cancelled.",
          "success" if cancelled else "error")
    return redirect(url_for("consultations.index"))
