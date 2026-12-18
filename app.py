import os
import psycopg2
from psycopg2.extras import RealDictCursor
from dotenv import load_dotenv
from flask import Flask, render_template, request, redirect, url_for, flash

load_dotenv()
app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "dev-key")
def get_conn():
    url = os.getenv("DATABASE_URL")
    if url:
        return psycopg2.connect(url)
    return psycopg2.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=os.getenv("DB_PORT", "5432"),
        dbname=os.getenv("DB_NAME"),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
    )


def run(sql, params=None, fetch=True):
    conn = get_conn()
    try:
        with conn:  # commit on success, rollback on error
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(sql, params)
                return cur.fetchall() if fetch else []
    finally:
        conn.close()


def db_error(e):
    msg = getattr(getattr(e, "diag", None), "message_primary", None) or str(e)
    flash(msg, "danger")

@app.route("/", methods=["GET", "POST"])
def index():
    if request.method == "POST":
        plate = request.form["platenumber"].strip().upper()
        try:
            if request.form["action"] == "entry":
                r = run("SELECT * FROM park_vehicle(%s, %s)",
                        (plate, int(request.form["zoneid"])))[0]
                flash(f"{plate} parked in slot {r['out_slotcode']} "
                      f"at {r['out_entrytime'].strftime('%H:%M:%S')}", "success")
            else:
                r = run("SELECT * FROM exit_vehicle(%s)", (plate,))[0]
                flash(f"{plate} exited from {r['out_slotcode']}, "
                      f"duration {str(r['out_duration']).split('.')[0]}", "success")
        except psycopg2.Error as e:
            db_error(e)
        return redirect(url_for("index"))

    zones = run("SELECT zoneid, zonename FROM parkingzones ORDER BY zoneid")
    occupancy = run("""
        SELECT z.zonename, z.capacity,
               count(ps.sessionid) AS occupied,
               z.capacity - count(ps.sessionid) AS free,
               round(100.0 * count(ps.sessionid) / z.capacity, 1) AS pct
        FROM parkingzones z
        JOIN parkingslots s ON s.zoneid = z.zoneid
        LEFT JOIN parkingsessions ps ON ps.slotid = s.slotid
             AND ps.status = 'Active' AND ps.exittime IS NULL
        GROUP BY z.zoneid, z.zonename, z.capacity ORDER BY z.zoneid""")
    parked = run("""
        SELECT v.platenumber, v.ownername, v.category, z.zonename,
               s.slotcode, ps.entrytime,
               date_trunc('second', now()::timestamp - ps.entrytime) AS parked_for
        FROM parkingsessions ps
        JOIN vehicles v ON v.vehicleid = ps.vehicleid
        JOIN parkingslots s ON s.slotid = ps.slotid
        JOIN parkingzones z ON z.zoneid = s.zoneid
        WHERE ps.status = 'Active' AND ps.exittime IS NULL
        ORDER BY ps.entrytime""")
    return render_template("index.html", zones=zones,
                           occupancy=occupancy, parked=parked)



@app.route("/history")
def history():
    plate = request.args.get("plate", "").strip().upper()
    if plate:
        rows = run("""
            SELECT ps.sessionid, v.platenumber, v.ownername, z.zonename,
                   s.slotcode, ps.entrytime, ps.exittime, ps.status,
                   ps.exittime - ps.entrytime AS duration
            FROM parkingsessions ps
            JOIN vehicles v ON v.vehicleid = ps.vehicleid
            JOIN parkingslots s ON s.slotid = ps.slotid
            JOIN parkingzones z ON z.zoneid = s.zoneid
            WHERE v.platenumber = %s
            ORDER BY ps.entrytime DESC LIMIT 100""", (plate,))
    else:
        rows = run("""
            SELECT ps.sessionid, v.platenumber, v.ownername, z.zonename,
                   s.slotcode, ps.entrytime, ps.exittime, ps.status,
                   ps.exittime - ps.entrytime AS duration
            FROM parkingsessions ps
            JOIN vehicles v ON v.vehicleid = ps.vehicleid
            JOIN parkingslots s ON s.slotid = ps.slotid
            JOIN parkingzones z ON z.zoneid = s.zoneid
            ORDER BY ps.entrytime DESC LIMIT 100""")
    return render_template("history.html", rows=rows, plate=plate)


@app.route("/vehicles", methods=["GET", "POST"])
def vehicles():
    if request.method == "POST":
        try:
            run("INSERT INTO vehicles (platenumber, ownername, category) "
                "VALUES (%s, %s, %s)",
                (request.form["platenumber"].strip().upper(),
                 request.form["ownername"].strip(),
                 request.form["category"]), fetch=False)
            flash("Vehicle registered", "success")
        except psycopg2.Error as e:
            db_error(e)
        return redirect(url_for("vehicles"))
    rows = run("SELECT * FROM vehicles WHERE platenumber NOT LIKE 'BLK-%%' "
               "ORDER BY vehicleid")
    return render_template("vehicles.html", rows=rows)

PERF_QUERIES = {
    "Slot history (slotid = 72)":
        "SELECT * FROM parkingsessions WHERE slotid = 72",
    "Vehicle history (vehicleid = 100)":
        "SELECT * FROM parkingsessions WHERE vehicleid = 100",
    "Last 30 days (entrytime range)":
        "SELECT * FROM parkingsessions "
        "WHERE entrytime >= now()::timestamp - interval '30 days'",
    "Active sessions (status = 'Active')":
        "SELECT * FROM parkingsessions WHERE status = 'Active'",
    "Plate lookup (HASH index)":
        "SELECT * FROM vehicles WHERE platenumber = 'BLK-00100'",
}


@app.route("/performance")
def performance():
    plans = {}
    for title, sql in PERF_QUERIES.items():
        rows = run("EXPLAIN (ANALYZE, BUFFERS) " + sql)
        plans[title] = "\n".join(r["QUERY PLAN"] for r in rows)
    indexes = run("""
        SELECT i.tablename, i.indexname, i.indexdef,
               pg_size_pretty(pg_relation_size(
                   (quote_ident(i.schemaname)||'.'||quote_ident(i.indexname))::regclass)) AS size
        FROM pg_indexes i
        WHERE i.schemaname = 'public'
        ORDER BY i.tablename, i.indexname""")
    return render_template("performance.html", plans=plans, indexes=indexes)


if __name__ == "__main__":
    app.run(debug=True)