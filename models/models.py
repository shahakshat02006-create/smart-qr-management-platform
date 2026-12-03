from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin

db = SQLAlchemy()


class User(UserMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)

    username = db.Column(
        db.String(100),
        nullable=False
    )

    email = db.Column(
        db.String(120),
        unique=True,
        nullable=False
    )

    password = db.Column(
        db.String(255),
        nullable=False
    )

    qr_codes = db.relationship(
        "QRCode",
        backref="user",
        lazy=True
    )

    scan_history = db.relationship(
        "ScanHistory",
        backref="user",
        lazy=True
    )


class QRCode(db.Model):
    __tablename__ = "qr_codes"

    id = db.Column(db.Integer, primary_key=True)

    qr_text = db.Column(
        db.String(500),
        nullable=False
    )

    image_name = db.Column(
        db.String(255),
        nullable=False
    )

    category = db.Column(
    db.String(100),
    default="General"
    )

    scan_count = db.Column(
    db.Integer,
    default=0
    )

    favorite = db.Column(
        db.Boolean,
        default=False
    )

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=False
    )
    

class ScanHistory(db.Model):
    
    __tablename__ = "scan_history"

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    scanned_text = db.Column(
        db.Text,
        nullable=False
    )

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=False
    )    