from flask_sqlalchemy import SQLAlchemy

# Shared SQLAlchemy database instance.
# Initialized by the Flask application factory.
db = SQLAlchemy()
