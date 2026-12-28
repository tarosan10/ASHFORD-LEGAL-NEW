"""Passwords: every user changes their own; the Admin resets a forgotten one."""
from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from access import admin_required, login_required
from db import get_connection
import login_limit

bp = Blueprint("account", __name__, url_prefix="/account")


@bp.route("/password", methods=["GET", "POST"])
@login_required
def password():
    """Change my own password (needs the current one)."""
    if request.method == "GET":
        return render_template("account/password.html")
    current = request.form.get("current", "")
    new = request.form.get("new", "")
    conn = get_connection()
    try:
        cur = conn.cursor()
        # My stored hash (the ID comes from the session, never from the form).
        cur.execute("SELECT password_hash FROM `USER` WHERE user_id = %s", (session["user_id"],))
        stored = cur.fetchone()[0]
        error = None
        if not check_password_hash(stored, current):
            error = "Your current password is not correct."
        elif len(new) < 8:
            error = "The new password needs at least 8 characters."
        elif new != request.form.get("confirm", ""):
            error = "The two new passwords do not match."
        if error is None:
            # Store only the hash of the new password.
            cur.execute("UPDATE `USER` SET password_hash = %s WHERE user_id = %s",
                        (generate_password_hash(new), session["user_id"]))
            conn.commit()
    finally:
        conn.rollback()
        conn.close()
    if error:
        flash(error, "error")
        return render_template("account/password.html"), 400
    flash("Password changed.", "success")
    return redirect(url_for("account.password"))


@bp.route("/reset", methods=["GET", "POST"])
@admin_required
def reset():
    """Admin sets a temporary password for another user who forgot theirs."""
    status = 200
    conn = get_connection()
    try:
        cur = conn.cursor(dictionary=True)
        if request.method == "POST":
            user_id = request.form.get("user_id", type=int)
            new = request.form.get("new", "")
            if len(new) < 8:
                flash("The temporary password needs at least 8 characters.", "error")
                status = 400
            else:
                # Never the Admin's own account: that one uses the change page.
                cur.execute("UPDATE `USER` SET password_hash = %s WHERE user_id = %s AND user_id <> %s",
                            (generate_password_hash(new), user_id, session["user_id"]))
                if cur.rowcount == 1:
                    conn.commit()
                    # A reset also lifts the login lock for that user.
                    cur.execute("SELECT email FROM `USER` WHERE user_id = %s", (user_id,))
                    login_limit.clear(cur.fetchone()["email"])
                    flash("Temporary password set. Ask the user to change it after logging in.", "success")
                    return redirect(url_for("account.reset"))
                flash("Choose a user.", "error")
                status = 400
        # Everyone except me, for the dropdown.
        cur.execute("SELECT user_id, name, email FROM `USER` WHERE user_id <> %s ORDER BY name",
                    (session["user_id"],))
        users = cur.fetchall()
        cur.close()
    finally:
        conn.rollback()
        conn.close()
    return render_template("account/reset.html", users=users), status
