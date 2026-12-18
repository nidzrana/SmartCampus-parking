# Smart Campus Parking & Slot Allocation System

Advanced Database Management Systems - Semester Project

| | |
|---|---|
| **Developed by** | Nida Farooq Rana |

## Overview

A database-driven prototype for managing campus parking: vehicle registration, parking zones, slot allocation, entry/exit logging, parking history and zone occupancy. The focus of the project is the **database layer**: transactional slot allocation without double-booking, indexing, clustering, hashing and query-plan analysis with `EXPLAIN (ANALYZE, BUFFERS)`.

## Tech Stack

- **Database:** PostgreSQL 18 (pgAdmin 4 for administration)
- **Backend:** Python, Flask, psycopg2
- **Frontend:** HTML, Bootstrap 5, Jinja2

## Database Design

| Table | Key columns |
|---|---|
| Vehicles | VehicleID (PK), PlateNumber (UNIQUE), OwnerName, Category (Car / Bike / Van) |
| ParkingZones | ZoneID (PK), ZoneName, Capacity |
| ParkingSlots | SlotID (PK), ZoneID (FK), SlotCode, IsActive, UNIQUE (ZoneID, SlotCode) |
| ParkingSessions | SessionID (PK), VehicleID (FK), SlotID (FK), EntryTime, ExitTime, Status |

Relationships: ParkingZones 1:N ParkingSlots, ParkingSlots 1:N ParkingSessions, Vehicles 1:N ParkingSessions.

### Constraints

- CHECK on `Category` (Car, Bike, Van)
- CHECK on session consistency: `Active` sessions have no `ExitTime`, `Completed` sessions have one
- CHECK `ExitTime >= EntryTime`, CHECK `Capacity >= 0`
- NOT NULL on all key business columns

## Concurrency and Double-Allocation Prevention

- **Atomic allocation:** the `park_vehicle(plate, zone)` function runs in a single transaction. It validates the vehicle, locks a free slot with `SELECT ... FOR UPDATE SKIP LOCKED` and inserts the session. Concurrent requests therefore receive different slots instead of blocking each other.
- **Exit:** `exit_vehicle(plate)` completes the active session and returns the parking duration.
- **Safety net (partial unique indexes):**
  - `unique_active_slot` on `ParkingSessions(SlotID) WHERE Status = 'Active' AND ExitTime IS NULL`
  - `unique_active_vehicle` on `ParkingSessions(VehicleID) WHERE Status = 'Active' AND ExitTime IS NULL`
- Tested with two sessions: `SKIP LOCKED` skipped a locked row, `NOWAIT` raised SQLSTATE `55P03`, and direct duplicate inserts raised `23505`.

## Advanced DBMS Concepts Demonstrated

| Concept | Implementation |
|---|---|
| File organization | PostgreSQL heap storage: `ctid` (page, row), 935 heap pages for 100,000+ sessions |
| B-tree / primary index | Primary keys, `idx_sessions_entrytime`, composite `idx_sessions_slot_entry (SlotID, EntryTime)` |
| Secondary indexes | `idx_sessions_slotid`, `idx_sessions_vehicleid`, `idx_sessions_status`, `idx_slots_zoneid` |
| Hashing | `idx_vehicles_plate_hash` (HASH on PlateNumber) compared with the B-tree; range queries cannot use it |
| Clustering | `CLUSTER parkingsessions USING idx_sessions_entrytime` (correlation 0.006 to 1.0) and its limitations |
| Query optimization | `EXPLAIN (ANALYZE, BUFFERS)` before and after indexing |

### Measured Results (100,003 sessions, single run, warm cache)

| Query | Before (Seq Scan) | After |
|---|---|---|
| `SlotID = 72` | 22.5 ms, 935 buffers | 1.3 ms, Bitmap Heap Scan |
| `EntryTime` last 30 days | 63.9 ms, 935 buffers | 5.1 ms, Bitmap Heap Scan |
| `VehicleID = 100` | 30.5 ms, 935 buffers | 0.25 ms, 45 buffers |
| After CLUSTER, 30-day query | 959 buffers | ~100 buffers (Index Scan) |

Results are reported as observed; execution time is affected by caching, and low-selectivity predicates (for example `Status = 'Completed'`) correctly stay on a sequential scan.

**CLUSTER limitations:** the order is not maintained for new rows, it takes an ACCESS EXCLUSIVE lock, it rewrites the whole table, and only one physical order is possible.

## Web Application

- **Dashboard:** vehicle entry and exit on one screen, live clock, zone occupancy bars, currently parked vehicles with entry time and parked duration
- **History:** parking history with plate filter
- **Vehicles:** register vehicles
- **Performance:** live `EXPLAIN (ANALYZE, BUFFERS)` plans and index list (admin view)

## Run Locally

1. Install Python 3 and PostgreSQL, create a database (for example `Smart_Campus_Parking`) and load the schema, sample data and functions.
2. Create and activate a virtual environment, then install dependencies:

```bash
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

3. Create a `.env` file (never commit it):

```
DB_HOST=localhost
DB_PORT=5432
DB_NAME=Smart_Campus_Parking
DB_USER=postgres
DB_PASSWORD=your_password
SECRET_KEY=any-long-random-text
```

Alternatively set a single `DATABASE_URL` connection string, which takes priority over the `DB_*` values.

4. Run the app and open `http://127.0.0.1:5000`:

```bash
python app.py
```

## Project Structure

```
app.py               Flask routes and database access
templates/           Jinja2 + Bootstrap pages
requirements.txt     Python dependencies
```

## Scope

Payment processing, cameras, IoT sensors and mobile applications are outside the scope of this prototype. There is no login; the app is an administrative demo and should not be exposed publicly for long.