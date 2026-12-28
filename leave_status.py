"""Who is on leave today. Shown only on Admin and Managing Partner pages."""


def on_leave_today(cur):
    """{attorney_id: last day of leave}. Needs a dictionary cursor."""
    # Approved leave that covers today.
    cur.execute(
        "SELECT attorney_id, end_date FROM LEAVE_REQUEST "
        "WHERE status = 'Approved' AND CURDATE() BETWEEN start_date AND end_date"
    )
    return {row["attorney_id"]: row["end_date"] for row in cur.fetchall()}
