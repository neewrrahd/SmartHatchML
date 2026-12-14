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

    candling_sessions = db.relationship(
        "CandlingSession",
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


# Legacy Raspberry Pi SHT45 historical records.
# Retained to preserve existing SQLite data.
# New environmental readings are stored in ControllerTelemetry.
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

    # Original MobileNetV2 prediction.
    # Stored values: fertile / infertile.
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
        db.String(100),
        nullable=True
    )

    egg = db.relationship(
        "Egg",
        back_populates="candling_results"
    )

    detection = db.relationship(
        "CandlingDetection",
        back_populates="candling_result",
        uselist=False
    )

    review = db.relationship(
        "CandlingReview",
        back_populates="candling_result",
        uselist=False,
        cascade="all, delete-orphan"
    )

    __table_args__ = (
        CheckConstraint(
            "classification IS NULL OR classification IN "
            "('fertile', 'infertile')",
            name="check_candling_classification"
        ),
        CheckConstraint(
            "confidence IS NULL OR confidence BETWEEN 0 AND 1",
            name="check_candling_confidence"
        ),
    )


class CandlingSession(db.Model):
    __tablename__ = "candling_sessions"

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    batch_id = db.Column(
        db.Integer,
        db.ForeignKey("incubation_batches.id"),
        nullable=False
    )

    source_image_path = db.Column(
        db.String(255),
        nullable=False
    )

    annotated_image_path = db.Column(
        db.String(255),
        nullable=True
    )

    results_json_path = db.Column(
        db.String(255),
        nullable=True
    )

    detection_count = db.Column(
        db.Integer,
        nullable=False,
        default=0
    )

    status = db.Column(
        db.String(30),
        nullable=False,
        default="pending_assignment"
    )

    created_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc)
    )

    batch = db.relationship(
        "IncubationBatch",
        back_populates="candling_sessions"
    )

    detections = db.relationship(
        "CandlingDetection",
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="CandlingDetection.detection_index"
    )

    __table_args__ = (
        CheckConstraint(
            "status IN "
            "('pending_assignment', 'partially_assigned', "
            "'assigned', 'failed', 'no_detections')",
            name="check_candling_session_status"
        ),
        CheckConstraint(
            "detection_count >= 0",
            name="check_candling_detection_count"
        ),
    )


class CandlingDetection(db.Model):
    __tablename__ = "candling_detections"

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    session_id = db.Column(
        db.Integer,
        db.ForeignKey("candling_sessions.id"),
        nullable=False
    )

    detection_index = db.Column(
        db.Integer,
        nullable=False
    )

    # JSON string containing [x1, y1, x2, y2].
    bbox_json = db.Column(
        db.Text,
        nullable=False
    )

    yolo_confidence = db.Column(
        db.Float,
        nullable=False
    )

    # Original MobileNetV2 prediction.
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

    crop_path = db.Column(
        db.String(255),
        nullable=True
    )

    error = db.Column(
        db.Text,
        nullable=True
    )

    # Remains NULL until the user manually assigns the detection.
    assigned_egg_id = db.Column(
        db.Integer,
        db.ForeignKey("eggs.id"),
        nullable=True
    )

    # Created after successful association with an Egg record.
    candling_result_id = db.Column(
        db.Integer,
        db.ForeignKey("candling_results.id"),
        nullable=True,
        unique=True
    )

    created_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc)
    )

    session = db.relationship(
        "CandlingSession",
        back_populates="detections"
    )

    assigned_egg = db.relationship(
        "Egg",
        foreign_keys=[assigned_egg_id]
    )

    candling_result = db.relationship(
        "CandlingResult",
        back_populates="detection"
    )

    __table_args__ = (
        UniqueConstraint(
            "session_id",
            "detection_index",
            name="unique_detection_per_session"
        ),
        CheckConstraint(
            "detection_index >= 1",
            name="check_detection_index"
        ),
        CheckConstraint(
            "yolo_confidence BETWEEN 0 AND 1",
            name="check_yolo_confidence"
        ),
        CheckConstraint(
            "classification IS NULL OR classification IN "
            "('fertile', 'infertile')",
            name="check_detection_classification"
        ),
        CheckConstraint(
            "confidence IS NULL OR confidence BETWEEN 0 AND 1",
            name="check_detection_confidence"
        ),
    )


class CandlingReview(db.Model):
    __tablename__ = "candling_reviews"

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    candling_result_id = db.Column(
        db.Integer,
        db.ForeignKey("candling_results.id"),
        nullable=False,
        unique=True
    )

    # Human-reviewed classification.
    # The original ML prediction remains in CandlingResult.
    reviewed_classification = db.Column(
        db.String(50),
        nullable=False
    )

    reviewer_notes = db.Column(
        db.Text,
        nullable=True
    )

    reviewed_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc)
    )

    candling_result = db.relationship(
        "CandlingResult",
        back_populates="review"
    )

    __table_args__ = (
        CheckConstraint(
            "reviewed_classification IN ('fertile', 'infertile')",
            name="check_reviewed_classification"
        ),
    )


# ==========================================
# ESP32 CONTROLLER TELEMETRY
# ==========================================

class ControllerTelemetry(db.Model):

    __tablename__ = "controller_telemetry"

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    device_id = db.Column(
        db.String(64),
        nullable=False,
        index=True
    )

    received_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        index=True
    )

    temperature_c = db.Column(
        db.Float,
        nullable=True
    )

    humidity_percent = db.Column(
        db.Float,
        nullable=True
    )

    heater_state = db.Column(
        db.String(10),
        nullable=False,
        default="unknown"
    )

    heater_command = db.Column(
        db.String(10),
        nullable=True,
        default="unknown"
    )

    sensor_status = db.Column(
        db.String(20),
        nullable=False,
        default="not_connected"
    )

    wifi_rssi_dbm = db.Column(
        db.Integer,
        nullable=True
    )

    uptime_ms = db.Column(
        db.BigInteger,
        nullable=True
    )

    firmware_version = db.Column(
        db.String(32),
        nullable=True
    )

    __table_args__ = (

        CheckConstraint(
            "heater_state IN ('on', 'off', 'unknown')",
            name="check_controller_heater_state"
        ),

        CheckConstraint(
            "heater_command IS NULL OR "
            "heater_command IN ('on', 'off', 'unknown')",
            name="check_controller_heater_command"
        ),

        CheckConstraint(
            "sensor_status IN ('ok', 'error', 'not_connected')",
            name="check_controller_sensor_status"
        ),

        CheckConstraint(
            "temperature_c IS NULL OR "
            "temperature_c BETWEEN -40 AND 125",
            name="check_controller_temperature"
        ),

        CheckConstraint(
            "humidity_percent IS NULL OR "
            "humidity_percent BETWEEN 0 AND 100",
            name="check_controller_humidity"
        ),

        CheckConstraint(
            "wifi_rssi_dbm IS NULL OR "
            "wifi_rssi_dbm BETWEEN -127 AND 0",
            name="check_controller_wifi_rssi"
        ),

        CheckConstraint(
            "uptime_ms IS NULL OR uptime_ms >= 0",
            name="check_controller_uptime"
        ),

        CheckConstraint(
            "sensor_status != 'ok' OR "
            "(temperature_c IS NOT NULL AND "
            "humidity_percent IS NOT NULL)",
            name="check_controller_valid_measurement"
        ),


    )

# ==========================================
# ESP32 HEATER CONTROL STATE
# ==========================================

class ControllerControlState(db.Model):
    """Persistent desired heater-control state for the ESP32 controller."""

    __tablename__ = "controller_control_state"

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    mode = db.Column(
        db.String(12),
        nullable=False,
        default="automatic"
    )

    manual_command = db.Column(
        db.String(3),
        nullable=False,
        default="off"
    )

    version = db.Column(
        db.Integer,
        nullable=False,
        default=1
    )

    manual_target_c = db.Column(
        db.Float, nullable=False, default=37.5,
        server_default="37.5"
    )

    acknowledged_target_c = db.Column(db.Float, nullable=True)

    acknowledged_version = db.Column(
        db.Integer,
        nullable=False,
        default=0
    )

    acknowledged_mode = db.Column(
        db.String(12),
        nullable=True
    )

    acknowledged_manual_command = db.Column(
        db.String(3),
        nullable=True
    )

    acknowledged_device_id = db.Column(
        db.String(64),
        nullable=True
    )

    updated_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc)
    )

    acknowledged_at = db.Column(
        db.DateTime(timezone=True),
        nullable=True
    )

    __table_args__ = (
        CheckConstraint(
            "mode IN ('automatic', 'manual')",
            name="check_controller_control_mode"
        ),
        CheckConstraint(
            "manual_command IN ('on', 'off')",
            name="check_controller_manual_command"
        ),
        CheckConstraint(
            "manual_target_c BETWEEN 30.0 AND 38.0",
            name="check_controller_manual_target"
        ),
        CheckConstraint(
            "version >= 1",
            name="check_controller_control_version"
        ),
        CheckConstraint(
            "acknowledged_version >= 0",
            name="check_controller_acknowledged_version"
        ),
        CheckConstraint(
            "acknowledged_mode IS NULL OR "
            "acknowledged_mode IN ('automatic', 'manual')",
            name="check_controller_acknowledged_mode"
        ),
        CheckConstraint(
            "acknowledged_manual_command IS NULL OR "
            "acknowledged_manual_command IN ('on', 'off')",
            name="check_controller_acknowledged_manual_command"
        ),
    )


# ==========================================
# TEMPORARY CANDLING HEATER INTERLOCK
# ==========================================

class CandlingInterlockState(db.Model):
    """Persistent desired and acknowledged ESP32 candling-inhibit state.

    Protocol v2 uses a monotonically increasing revision and a latched inhibit.
    ``requested_until`` remains nullable for compatibility with old databases,
    but is no longer used to expire a safety inhibit.
    """

    __tablename__ = "candling_interlock_state"

    id = db.Column(db.Integer, primary_key=True)

    request_id = db.Column(
        db.String(64),
        nullable=True
    )

    revision = db.Column(
        db.Integer,
        nullable=False,
        default=1,
        server_default="1"
    )

    requested_inhibit = db.Column(
        db.Boolean,
        nullable=False,
        default=False,
        server_default="0"
    )

    requested_until = db.Column(
        db.DateTime(timezone=True),
        nullable=True
    )

    acknowledged_request_id = db.Column(
        db.String(64),
        nullable=True
    )

    acknowledged_revision = db.Column(
        db.Integer,
        nullable=True
    )

    acknowledged_inhibit = db.Column(
        db.Boolean,
        nullable=True
    )

    acknowledged_device_id = db.Column(
        db.String(64),
        nullable=True
    )

    heater_output_command_off = db.Column(
        db.Boolean,
        nullable=True
    )

    updated_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc)
    )

    acknowledged_at = db.Column(
        db.DateTime(timezone=True),
        nullable=True
    )

    __table_args__ = (
        CheckConstraint(
            "request_id IS NULL OR length(request_id) BETWEEN 1 AND 64",
            name="check_candling_interlock_request_id"
        ),
        CheckConstraint(
            "acknowledged_request_id IS NULL OR "
            "length(acknowledged_request_id) BETWEEN 1 AND 64",
            name="check_candling_interlock_ack_request_id"
        ),
        CheckConstraint(
            "revision >= 1",
            name="check_candling_interlock_revision"
        ),
        CheckConstraint(
            "acknowledged_revision IS NULL OR acknowledged_revision >= 1",
            name="check_candling_interlock_ack_revision"
        ),
    )
