"""Database models: User, Category, Transaction, Budget."""
from datetime import datetime, timezone

from flask_login import UserMixin
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import check_password_hash, generate_password_hash

db = SQLAlchemy()

TRANSACTION_TYPES = ("income", "expense")

DEFAULT_CATEGORIES = {
    "expense": ["Food", "Transport", "Utilities", "Rent", "Shopping", "Health",
                "Education", "Entertainment", "Other"],
    "income": ["Salary", "Freelance", "Scholarship", "Gift", "Other"],
}


def utcnow():
    return datetime.now(timezone.utc)


class User(UserMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), nullable=False)
    email = db.Column(db.String(255), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    currency = db.Column(db.String(3), nullable=False, default="BDT")
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    categories = db.relationship("Category", backref="user", cascade="all, delete-orphan", lazy="dynamic")
    transactions = db.relationship("Transaction", backref="user", cascade="all, delete-orphan", lazy="dynamic")
    budgets = db.relationship("Budget", backref="user", cascade="all, delete-orphan", lazy="dynamic")

    def set_password(self, password: str) -> None:
        # Salted, one-way hash (scrypt by default in Werkzeug 3). Plain passwords are never stored.
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)


class Category(db.Model):
    __tablename__ = "categories"
    __table_args__ = (
        db.UniqueConstraint("user_id", "name", "type", name="uq_category_user_name_type"),
        db.CheckConstraint("type IN ('income', 'expense')", name="ck_category_type"),
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name = db.Column(db.String(50), nullable=False)
    type = db.Column(db.String(10), nullable=False)

    def to_dict(self):
        return {"id": self.id, "name": self.name, "type": self.type}


class Transaction(db.Model):
    __tablename__ = "transactions"
    __table_args__ = (
        db.CheckConstraint("amount > 0", name="ck_transaction_amount_positive"),
        db.CheckConstraint("type IN ('income', 'expense')", name="ck_transaction_type"),
        db.Index("ix_transactions_user_date", "user_id", "date"),
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    category_id = db.Column(db.Integer, db.ForeignKey("categories.id", ondelete="RESTRICT"), nullable=False)
    type = db.Column(db.String(10), nullable=False)
    amount = db.Column(db.Numeric(12, 2), nullable=False)
    description = db.Column(db.String(255), nullable=False, default="")
    date = db.Column(db.Date, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    category = db.relationship("Category", lazy="joined")

    def to_dict(self):
        return {
            "id": self.id,
            "type": self.type,
            "amount": float(self.amount),
            "description": self.description,
            "date": self.date.isoformat(),
            "category_id": self.category_id,
            "category": self.category.name if self.category else None,
        }


class Budget(db.Model):
    __tablename__ = "budgets"
    __table_args__ = (db.UniqueConstraint("user_id", "month", name="uq_budget_user_month"),)

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    month = db.Column(db.String(7), nullable=False)  # "YYYY-MM"
    amount = db.Column(db.Numeric(12, 2), nullable=False)


def seed_default_categories(user: User) -> None:
    for type_, names in DEFAULT_CATEGORIES.items():
        for name in names:
            db.session.add(Category(user_id=user.id, name=name, type=type_))
