SmartHatchML Step 2 - Candling Frontend Integration
==================================================

Files in this package are intended for the existing SmartHatchML repository.

UPDATED FILES
-------------
templates/index.html
app/services/candling_service.py
tests/test_candling_api.py

NEW FILES
---------
templates/partials/candling.html
static/css/candling.css
static/js/candling.js

INSTALLATION
------------
1. Stop the running SmartHatchML Flask application.
2. Back up the existing files before extracting this package.
3. Extract this archive into the SmartHatchML project root, preserving paths:
      tar -xzf smarthatch_step2_candling_frontend_update.tar.gz -C ~/SmartHatchML
4. Activate the existing virtual environment.
5. Check JavaScript syntax:
      node --check static/js/candling.js
6. Run candling API tests:
      python -m pytest tests/test_candling_api.py -q
7. Start the application using the existing project startup command.
8. Open the dashboard and perform a hard refresh (Ctrl+F5).

IMPORTANT
---------
- This update uses the existing multipart image-upload API. It does not add webcam/live capture.
- Existing backend classification values are `fertile` and `infertile`. The UI displays those values as-is.
- Manual review is stored separately and does not overwrite the original ML prediction.
- No egg is automatically removed.
- The update does not change the ML models or inference pipeline.
- Review queue responses now include detection metadata and an existing crop-image URL.
- Do not commit generated inference images, runtime database files, or backups.
