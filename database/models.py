from datetime import datetime, timezone

from sqlalchemy import CheckConstraint, UniqueConstraint

from database.database import db


class IncubationBatch(db.Model):
    __tablename__ = "incubation_batches"

    id = db.Column(db.Integer, primary_key=True)

    batch_code = db.Column(
        db.String(40),
        unique=True,
        nullable=False
    )

    start_date = db.Column(
        db.Date,
        nullable=False
    )

    status = db.Column(
        db.String(20),
        nullable=False,
        default="active"
    )

    notes = db.Column(db.Text, nullable=True)

    created_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc)
    )

    eggs = db.relationship(
        "Egg",
        back_populates="batch",
        cascade="all, delete-orphan"
    )

    __table_args__ = (
        CheckConstraint(
            "status IN ('active', 'completed', 'archived')",
            name="check_batch_status"
        ),
    )


class Egg(db.Model):
    __tablename__ = "eggs"

    id = db.Column(db.Integer, primary_key=True)

    batch_id = db.Column(
        db.Integer,
        db.ForeignKey("incubation_batches.id"),
        nullable=False
    )

    position = db.Column(
        db.Integer,
        nullable=False
    )

    egg_code = db.Column(
        db.String(40),
        nullable=True
    )

    status = db.Column(
        db.String(20),
        nullable=False,
        default="incubating"
    )

    created_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc)
    )

    batch = db.relationship(
        "IncubationBatch",
        back_populates="eggs"
    )

    candling_results = db.relationship(
        "CandlingResult",
        back_populates="egg",
        cascade="all, delete-orphan"
    )

    __table_args__ = (
        UniqueConstraint(
            "batch_id",
            "position",
            name="unique_egg_position_per_batch"
        ),
        CheckConstraint(
            "position BETWEEN 1 AND 30",
            name="check_egg_position"
        ),
        CheckConstraint(
            "status IN ('incubating', 'removed', 'hatched', 'archived')",
            name="check_egg_status"
        ),
    )


class EnvironmentReading(db.Model):
    __tablename__ = "environment_readings"

    id = db.Column(db.Integer, primary_key=True)

    recorded_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc)
    )

    temperature_c = db.Column(
        db.Float,
        nullable=True
    )

    humidity_percent = db.Column(
        db.Float,
        nullable=True
    )

    sensor_status = db.Column(
        db.String(20),
        nullable=False,
        default="ok"
    )


class CandlingResult(db.Model):
    __tablename__ = "candling_results"

    id = db.Column(db.Integer, primary_key=True)

    egg_id = db.Column(
        db.Integer,
        db.ForeignKey("eggs.id"),
        nullable=False
    )

    captured_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc)
    )

    classification = db.Column(
        db.String(50),
        nullable=True
    )

    confidence = db.Column(
        db.Float,
        nullable=True
    )

    review_required = db.Column(
        db.Boolean,
        nullable=False,
        default=True
    )

    image_path = db.Column(
        db.String(255),
        nullable=True
    )

    model_version = db.Column(
        db.String(50),
        nullable=True
    )

    egg = db.relationship(
        "Egg",
        back_populates="candling_results"
    )

    __table_args__ = (
        CheckConstraint(
            "classification IS NULL OR classification IN "
            "('visible_embryonic_development', "
            "'no_visible_embryonic_development')",
            name="check_candling_classification"
        ),
        CheckConstraint(
            "confidence IS NULL OR confidence BETWEEN 0 AND 1",
            name="check_candling_confidence"
        ),
    )
