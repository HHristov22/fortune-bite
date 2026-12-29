"""Build historical fixtures in a single transaction on the isolated test DB."""

from data.database import runtime


def set_historical_event(conn, statement, params):
    # The table lock covers only this transaction. On error PostgreSQL rolls
    # back the trigger change too. Never relax the guard for an API request.
    assert runtime.local and conn.in_transaction()
    conn.exec_driver_sql("ALTER TABLE events DISABLE TRIGGER event_deadline_fixed")
    conn.execute(statement, params)
    conn.exec_driver_sql("ALTER TABLE events ENABLE TRIGGER event_deadline_fixed")
