SMARTHATCHML - CANDLING ZERO-DETECTION STATUS UPDATE
===================================================

Purpose
-------
Adds a dedicated "no_detections" candling session status.

Behavior
--------
- A successful ML run with zero detections is saved as "no_detections".
- A successful ML run with detections starts as "pending_assignment".
- Existing assignment transitions remain:
    pending_assignment -> partially_assigned -> assigned
- A real pipeline exception remains "failed".
- Historical zero-detection sessions are migrated to "no_detections",
  except sessions already marked "failed".
- The dashboard distinguishes "No eggs detected" from "Failed".
- Assignments are rejected for sessions that contain no detections.

Files included
--------------
app/__init__.py
app/config.py
app/routes/candling.py
app/services/candling_service.py
database/candling_session_migration.py        [NEW]
database/controller_migration.py
database/models.py
static/js/candling.js
templates/partials/candling.html
tests/test_candling_api.py
tests/test_candling_session_migration.py      [NEW]

Deployment safety
-----------------
1. Stop the SmartHatchML Flask application cleanly.
2. From ~/SmartHatchML, inspect:
       git status -sb
   Do not overwrite unrelated uncommitted work.
3. Back up the current source files.
4. Back up the ACTUAL SQLite database file before restarting the app.
   Check the DATABASE_URL in .env / your service environment first.
   Do not assume the database path if DATABASE_URL has been customized.
5. Copy this archive to the Raspberry Pi, then inspect it:
       tar -tzf /tmp/SmartHatchML_candling_status_update.tar.gz
6. From ~/SmartHatchML, extract the archive:
       tar -xzf /tmp/SmartHatchML_candling_status_update.tar.gz
7. Run the focused tests:
       .venv/bin/python -m pytest \
           tests/test_candling_api.py \
           tests/test_candling_session_migration.py -v
8. If the focused tests pass, run the complete test suite:
       .venv/bin/python -m pytest -v
9. Restart SmartHatchML. On application startup, create_app() runs
   db.create_all(), the existing controller migration, and then the new
   candling-session migration.
10. Verify /api/health and inspect the candling session history.

Database migration details
--------------------------
The migration rebuilds candling_sessions only when the old SQLite CHECK
constraint does not allow "no_detections". It preserves the existing row IDs,
column values, foreign-key definitions, explicit indexes, and triggers.
It validates related foreign keys before committing. If an unexpected schema,
status, custom CHECK, or UNIQUE constraint is detected, it stops rather than
silently discarding that schema.

The migration also corrects historical sessions with detection_count = 0
to "no_detections", except sessions already marked "failed".

The migration is idempotent. Re-running it does not repeatedly rebuild a
table that already permits "no_detections".

Testing note
------------
The migration regression test was executed successfully in the build
environment. Python syntax checks and JavaScript syntax checks also passed.
Run the focused API tests and full project test suite on the Raspberry Pi
using the project's .venv before treating the update as deployed.
