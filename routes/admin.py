"""Admin pages: case types (Feature 1), lawyers (Feature 2) and clients (Feature 3)."""
from decimal import Decimal, InvalidOperation

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from werkzeug.security import generate_password_hash
from mysql.connector import IntegrityError

from access import admin_required
from db import get_connection
from leave_status import on_leave_today
from text_keys import same_key

bp = Blueprint("admin", __name__, url_prefix="/admin")

# The insert for each lawyer_type's subtype table (fixed strings, never built from input).
SUBTYPE_INSERT = {
    "General Attorney": "INSERT INTO GENERAL_ATTORNEY (user_id, desk_number) VALUES (%s, %s)",
    "Managing Partner": "INSERT INTO MANAGING_PARTNER (user_id, appointed_date) VALUES (%s, CURDATE())",
}


@bp.route("/")
@admin_required
def home():
    """Home page for the Admin role."""
    return render_template("admin/home.html")


def parse_money(text):
    """A positive amount with at most 2 decimals that fits DECIMAL(10,2), else None."""
    try:
        value = Decimal(text.strip())
        if value.is_finite() and 0 < value < 100_000_000 and value == value.quantize(Decimal("0.01")):
            return value
    except InvalidOperation:
        pass
    return None


# ------------------------------------------------ Feature 1: case types and fees
@bp.route("/case-types")
@admin_required
def case_types():
    """List every case type with its fee and how many cases use it."""
    conn = get_connection()
    try:
        cur = conn.cursor(dictionary=True)
        # LEFT JOIN keeps types with no cases; COUNT(cas.case_id) is then 0.
        cur.execute(
            "SELECT ctype.type_id, ctype.type_name, ctype.fee, COUNT(cas.case_id) AS case_count "
            "FROM CASE_TYPE ctype LEFT JOIN `CASE` cas ON cas.type_id = ctype.type_id "
            "GROUP BY ctype.type_id, ctype.type_name, ctype.fee ORDER BY ctype.type_name"
        )
        types = cur.fetchall()
        cur.close()
    finally:
        conn.close()
    return render_template("admin/case_types.html", types=types)


@bp.route("/case-types/save", methods=["POST"])
@admin_required
def save_case_type():
    """Create a type (no type_id) or change the name and fee of an existing one."""
    type_id = request.form.get("type_id", type=int)
    name = request.form.get("type_name", "").strip()
    fee = parse_money(request.form.get("fee", ""))
    if not name or len(name) > 100 or fee is None:
        flash("Enter a name (up to 100 characters) and a fee above 0 with at most 2 decimals.", "error")
        return redirect(url_for("admin.case_types"))
    conn = get_connection()
    try:
        cur = conn.cursor()
        # Is the name taken by a different type? (type_name is also UNIQUE.)
        cur.execute(
            "SELECT type_id FROM CASE_TYPE WHERE LOWER(type_name) = LOWER(%s) AND type_id <> %s",
            (name, type_id or 0),
        )
        if cur.fetchone():
            flash("A case type with that name already exists.", "error")
            return redirect(url_for("admin.case_types"))
        if type_id:
            # Only CASE_TYPE changes. INVOICE.amount is its own copy, so old bills stay.
            cur.execute("UPDATE CASE_TYPE SET type_name = %s, fee = %s WHERE type_id = %s", (name, fee, type_id))
        else:
            # A new case type.
            cur.execute("INSERT INTO CASE_TYPE (type_name, fee) VALUES (%s, %s)", (name, fee))
        cur.close()
        conn.commit()
    except IntegrityError as error:  # someone saved the same name a moment ago (UNIQUE)
        if error.errno != 1062:  # 1062 = duplicate key; anything else is a real fault
            raise
        flash("A case type with that name already exists.", "error")
        return redirect(url_for("admin.case_types"))
    finally:
        conn.rollback()
        conn.close()
    flash("Case type saved.", "success")
    return redirect(url_for("admin.case_types"))


@bp.route("/case-types/<int:type_id>/delete", methods=["POST"])
@admin_required
def delete_case_type(type_id):
    """Delete a type, unless any case uses it."""
    conn = get_connection()
    try:
        cur = conn.cursor()
        # Delete only when no case points at this type (one guarded statement).
        cur.execute(
            "DELETE FROM CASE_TYPE WHERE type_id = %s "
            "AND NOT EXISTS (SELECT 1 FROM `CASE` WHERE type_id = %s)",
            (type_id, type_id),
        )
        deleted = cur.rowcount == 1
        cur.close()
        conn.commit()
    finally:
        conn.rollback()
        conn.close()
    if deleted:
        flash("Case type deleted.", "success")
    else:
        flash("This type cannot be deleted because cases use it.", "error")
    return redirect(url_for("admin.case_types"))


# ------------------------------------------------ Feature 2: lawyer directory
@bp.route("/lawyers", methods=["GET", "POST"])
@admin_required
def lawyers():
    """List lawyers (GET) or add one in a single transaction (POST)."""
    form = {k: request.form.get(k, "").strip() for k in ("name", "email", "lawyer_type", "registration_number", "desk_number", "salary", "expertise")}
    status = 200
    if request.method == "POST":
        password = request.form.get("password", "")
        email = form["email"].lower()
        salary = parse_money(form["salary"])
        registration_number = request.form.get("registration_number", "").strip().upper()
        desk_number = form["desk_number"].upper()  # only used for a General Attorney
        is_attorney = form["lawyer_type"] == "General Attorney"
        # comma separated; a dict keeps one of each, ignoring capitals
        fields = list({same_key(f.strip()): f.strip() for f in form["expertise"].split(",") if f.strip()}.values())
        errors = []
        if not form["name"] or len(form["name"]) > 100:
            errors.append("Enter a name of at most 100 characters.")
        if "@" not in email or len(email) > 255:
            errors.append("Enter a valid email address.")
        if len(password) < 8:
            errors.append("The temporary password needs at least 8 characters.")
        if form["lawyer_type"] not in SUBTYPE_INSERT:
            errors.append("Choose a lawyer type.")
        if not registration_number or len(registration_number) > 20:
            errors.append("Enter a registration number of at most 20 characters.")
        if is_attorney and (not desk_number or len(desk_number) > 10):
            errors.append("Enter a desk number of at most 10 characters.")
        if salary is None:
            errors.append("Enter a salary above 0.")
        if not fields or any(len(f) > 100 for f in fields):
            errors.append("Enter at least one field of expertise (up to 100 characters each).")

        if not errors:
            conn = get_connection()
            try:
                cur = conn.cursor()
                # Is the email already used by any user? (email is also UNIQUE.)
                cur.execute("SELECT user_id FROM `USER` WHERE email = %s", (email,))
                email_taken = cur.fetchone() is not None
                # Registration numbers are unique too: one per lawyer.
                cur.execute("SELECT user_id FROM LAWYER WHERE registration_number = %s", (registration_number,))
                number_taken = cur.fetchone() is not None
                desk_taken = False
                if is_attorney:
                    # Desk numbers are unique too: one attorney per desk.
                    cur.execute("SELECT user_id FROM GENERAL_ATTORNEY WHERE desk_number = %s", (desk_number,))
                    desk_taken = cur.fetchone() is not None
                if email_taken:
                    errors.append("That email is already registered.")
                elif number_taken:
                    errors.append("That registration number is already registered.")
                elif desk_taken:
                    errors.append("That desk number is already taken.")
                else:
                    # Step 1: the USER row (supertype), storing only the password hash.
                    cur.execute(
                        "INSERT INTO `USER` (name, email, password_hash) VALUES (%s, %s, %s)",
                        (form["name"], email, generate_password_hash(password)),
                    )
                    user_id = cur.lastrowid
                    # Step 2: the LAWYER row, sharing the same user_id.
                    cur.execute(
                        "INSERT INTO LAWYER (user_id, monthly_salary, registration_number) "
                        "VALUES (%s, %s, %s)",
                        (user_id, salary, registration_number),
                    )
                    # Step 3: the one subtype table for the chosen type.
                    extra = (desk_number,) if is_attorney else ()
                    # Insert the subclass row: desk number for an attorney, today's date for a partner.
                    cur.execute(SUBTYPE_INSERT[form["lawyer_type"]], (user_id, *extra))
                    for field in fields:
                        # Step 4: one row per field of expertise.
                        cur.execute(
                            "INSERT INTO LAWYER_EXPERTISE (user_id, field_of_expertise) VALUES (%s, %s)",
                            (user_id, field),
                        )
                    conn.commit()
                    flash("Lawyer added.", "success")
                    return redirect(url_for("admin.lawyers"))
            except IntegrityError as error:  # the same value was saved a moment ago (UNIQUE)
                if error.errno != 1062:  # 1062 = duplicate key; anything else is a real fault
                    raise
                errors.append("That email, registration number or desk number is already registered.")
            finally:
                conn.rollback()  # undoes a half-finished insert; nothing after commit
                conn.close()
        for message in errors:
            flash(message, "error")
        status = 400

    conn = get_connection()
    try:
        cur = conn.cursor(dictionary=True)
        # Every lawyer with name, email, type and salary (this page is Admin only).
        cur.execute(
            "SELECT law.user_id, law_user.name, law_user.email, urole.lawyer_type, law.monthly_salary, law.registration_number, "
            "gatt.desk_number, mpart.appointed_date "
            "FROM LAWYER law JOIN `USER` law_user ON law_user.user_id = law.user_id "
            "JOIN USER_ROLE urole ON urole.user_id = law.user_id AND urole.role = 'lawyer' "
            "LEFT JOIN GENERAL_ATTORNEY gatt ON gatt.user_id = law.user_id "
            "LEFT JOIN MANAGING_PARTNER mpart ON mpart.user_id = law.user_id ORDER BY law_user.name"
        )
        rows = cur.fetchall()
        # All expertise rows, grouped per lawyer below.
        cur.execute("SELECT user_id, field_of_expertise FROM LAWYER_EXPERTISE ORDER BY field_of_expertise")
        expertise = cur.fetchall()
        away = on_leave_today(cur)
        cur.close()
    finally:
        conn.close()
    for row in rows:
        row["expertise"] = [e["field_of_expertise"] for e in expertise if e["user_id"] == row["user_id"]]
    return render_template("admin/lawyers.html", lawyers=rows, form=form, away=away), status


@bp.route("/lawyers/<int:user_id>/delete", methods=["POST"])
@admin_required
def delete_lawyer(user_id):
    """Remove a lawyer who has no history: child rows first, then LAWYER and USER."""
    conn = get_connection()
    try:
        cur = conn.cursor()
        # Lock the lawyer row so nothing new can reference it while we check.
        cur.execute("SELECT user_id FROM LAWYER WHERE user_id = %s FOR UPDATE", (user_id,))
        if cur.fetchone() is None:
            abort(404)
        # Count every row that refers to this lawyer.
        cur.execute(
            "SELECT (SELECT COUNT(*) FROM `CASE` WHERE attorney_id = %s OR partner_id = %s) "
            "+ (SELECT COUNT(*) FROM DOC_REVIEW WHERE attorney_id = %s) "
            "+ (SELECT COUNT(*) FROM CONSULTATION WHERE lawyer_id = %s) "
            "+ (SELECT COUNT(*) FROM LEAVE_REQUEST WHERE attorney_id = %s OR partner_id = %s)",
            (user_id,) * 6,
        )
        if cur.fetchone()[0]:
            flash("This lawyer cannot be removed: they have cases, reviews, consultations or leave records.", "error")
            return redirect(url_for("admin.lawyers"))
        # Child rows first, then parents, because of the foreign keys.
        cur.execute("DELETE FROM LAWYER_EXPERTISE WHERE user_id = %s", (user_id,))
        # Subtype row: the lawyer is in only one of these two tables.
        cur.execute("DELETE FROM GENERAL_ATTORNEY WHERE user_id = %s", (user_id,))
        # The other subtype table (deletes 0 rows if not there).
        cur.execute("DELETE FROM MANAGING_PARTNER WHERE user_id = %s", (user_id,))
        # The LAWYER row.
        cur.execute("DELETE FROM LAWYER WHERE user_id = %s", (user_id,))
        # Finally the USER row.
        cur.execute("DELETE FROM `USER` WHERE user_id = %s", (user_id,))
        cur.close()
        conn.commit()
    finally:
        conn.rollback()  # all deletes or none
        conn.close()
    flash("Lawyer removed.", "success")
    return redirect(url_for("admin.lawyers"))


# ------------------------------------------------ Feature 3: client registration
# (form field, label, column width)
CLIENT_FIELDS = (("name", "Contact name", 100), ("email", "Email", 255),
                 ("company_name", "Company name", 150), ("company_address", "Company address", 255),
                 ("contact_phone", "Contact phone", 30))


@bp.route("/clients", methods=["GET", "POST"])
@admin_required
def clients():
    """List clients (GET) or register one: USER + CLIENT in one transaction (POST)."""
    form = {key: request.form.get(key, "").strip() for key, _, _ in CLIENT_FIELDS}
    status = 200
    if request.method == "POST":
        password = request.form.get("password", "")
        email = form["email"].lower()
        errors = [f"{label} is required (up to {size} characters)."
                  for key, label, size in CLIENT_FIELDS if not form[key] or len(form[key]) > size]
        if form["email"] and "@" not in email:
            errors.append("Enter a valid email address.")
        if len(password) < 8:
            errors.append("The temporary password needs at least 8 characters.")

        if not errors:
            conn = get_connection()
            try:
                cur = conn.cursor()
                # Is the email already used by any user? (email is also UNIQUE.)
                cur.execute("SELECT user_id FROM `USER` WHERE email = %s", (email,))
                if cur.fetchone():
                    errors.append("That email is already registered.")
                else:
                    # Step 1: the USER row, storing only the password hash.
                    cur.execute(
                        "INSERT INTO `USER` (name, email, password_hash) VALUES (%s, %s, %s)",
                        (form["name"], email, generate_password_hash(password)),
                    )
                    # Step 2: the CLIENT row (subtype), sharing the same user_id.
                    cur.execute(
                        "INSERT INTO CLIENT (user_id, company_name, company_address, contact_phone) "
                        "VALUES (%s, %s, %s, %s)",
                        (cur.lastrowid, form["company_name"], form["company_address"], form["contact_phone"]),
                    )
                    conn.commit()
                    flash("Client registered.", "success")
                    return redirect(url_for("admin.clients"))
            except IntegrityError as error:  # the same value was saved a moment ago (UNIQUE)
                if error.errno != 1062:  # 1062 = duplicate key; anything else is a real fault
                    raise
                errors.append("That email is already registered.")
            finally:
                conn.rollback()  # undoes a half-finished insert; nothing after commit
                conn.close()
        for message in errors:
            flash(message, "error")
        status = 400

    conn = get_connection()
    try:
        cur = conn.cursor(dictionary=True)
        # Every client with their login details and company (no password hash).
        cur.execute(
            "SELECT cli_user.name, cli_user.email, cli.company_name, cli.company_address, cli.contact_phone "
            "FROM CLIENT cli JOIN `USER` cli_user ON cli_user.user_id = cli.user_id ORDER BY cli.company_name"
        )
        rows = cur.fetchall()
        cur.close()
    finally:
        conn.close()
    return render_template("admin/clients.html", clients=rows, fields=CLIENT_FIELDS, form=form), status
