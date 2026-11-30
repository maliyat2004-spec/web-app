"""JSON API used by the dashboard. Every query is scoped to the logged-in user."""
import csv
import io
from datetime import date
from decimal import Decimal, InvalidOperation

from flask import Blueprint, Response, jsonify, request
from flask_login import current_user, login_required
from sqlalchemy import func, or_

from .models import TRANSACTION_TYPES, Budget, Category, Transaction, db

api_bp = Blueprint("api", __name__, url_prefix="/api")

MAX_AMOUNT = Decimal("999999999.99")
CENT = Decimal("0.01")


class ValidationError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.message = message
        self.status = status


@api_bp.errorhandler(ValidationError)
def _handle_validation(err):
    return jsonify(error=err.message), err.status


@api_bp.before_request
@login_required
def _require_login():
    """All /api routes require a logged-in user."""
    return None


# ---------------------------------------------------------------- helpers
def _json():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ValidationError("Request body must be a JSON object.")
    return data


def parse_amount(value, allow_zero=False):
    try:
        amount = Decimal(str(value).strip())
    except (InvalidOperation, TypeError, ValueError):
        raise ValidationError("Amount must be a number.")
    if not amount.is_finite():
        raise ValidationError("Amount must be a number.")
    amount = amount.quantize(CENT)
    if amount < 0 or (amount == 0 and not allow_zero):
        raise ValidationError("Amount must be greater than zero.")
    if amount > MAX_AMOUNT:
        raise ValidationError("Amount is too large.")
    return amount


def parse_date(value, field="date"):
    try:
        d = date.fromisoformat(str(value))
    except (TypeError, ValueError):
        raise ValidationError(f"{field.capitalize()} must be a valid date (YYYY-MM-DD).")
    if not 1900 <= d.year <= 2100:
        raise ValidationError(f"{field.capitalize()} is out of range.")
    return d


def month_range(value=None):
    """'YYYY-MM' -> (first day, first day of next month, 'YYYY-MM')."""
    if not value:
        today = date.today()
        value = f"{today.year:04d}-{today.month:02d}"
    try:
        year, month = (int(p) for p in value.split("-"))
        start = date(year, month, 1)
    except (ValueError, AttributeError):
        raise ValidationError("Month must look like YYYY-MM.")
    end = date(year + (month == 12), month % 12 + 1, 1)
    return start, end, f"{year:04d}-{month:02d}"


def shift_month(d, delta):
    idx = d.year * 12 + (d.month - 1) + delta
    return date(idx // 12, idx % 12 + 1, 1)


def owned_category(category_id, type_):
    try:
        category_id = int(category_id)
    except (TypeError, ValueError):
        raise ValidationError("Please choose a category.")
    cat = Category.query.filter_by(id=category_id, user_id=current_user.id).first()
    if cat is None:
        raise ValidationError("Category not found.")
    if cat.type != type_:
        raise ValidationError(f"'{cat.name}' is not an {type_} category.")
    return cat


def owned_transaction(tx_id):
    tx = Transaction.query.filter_by(id=tx_id, user_id=current_user.id).first()
    if tx is None:  # 404 whether it doesn't exist or belongs to someone else
        raise ValidationError("Transaction not found.", 404)
    return tx


def validate_transaction(data, existing=None):
    """Validate a full or partial payload, merged over an existing transaction."""
    merged = existing.to_dict() if existing else {}
    merged.update({k: v for k, v in data.items() if v is not None})

    type_ = merged.get("type")
    if type_ not in TRANSACTION_TYPES:
        raise ValidationError("Type must be 'income' or 'expense'.")
    if "amount" not in merged:
        raise ValidationError("Amount is required.")
    if "date" not in merged:
        raise ValidationError("Date is required.")
    description = str(merged.get("description") or "").strip()
    if len(description) > 255:
        raise ValidationError("Description must be 255 characters or fewer.")

    return {
        "type": type_,
        "amount": parse_amount(merged["amount"]),
        "date": parse_date(merged["date"]),
        "category_id": owned_category(merged.get("category_id"), type_).id,
        "description": description,
    }


def _sum(type_, start=None, end=None):
    q = db.session.query(func.coalesce(func.sum(Transaction.amount), 0)).filter(
        Transaction.user_id == current_user.id, Transaction.type == type_
    )
    if start:
        q = q.filter(Transaction.date >= start)
    if end:
        q = q.filter(Transaction.date < end)
    return Decimal(str(q.scalar() or 0))


def filtered_transactions():
    """Apply the query-string filters used by the table and the CSV export."""
    args = request.args
    q = Transaction.query.join(Category).filter(Transaction.user_id == current_user.id)

    type_ = args.get("type")
    if type_:
        if type_ not in TRANSACTION_TYPES:
            raise ValidationError("Invalid type filter.")
        q = q.filter(Transaction.type == type_)
    if args.get("category_id"):
        try:
            q = q.filter(Transaction.category_id == int(args["category_id"]))
        except ValueError:
            raise ValidationError("Invalid category filter.")
    if args.get("month"):
        start, end, _ = month_range(args["month"])
        q = q.filter(Transaction.date >= start, Transaction.date < end)
    if args.get("start"):
        q = q.filter(Transaction.date >= parse_date(args["start"], "start date"))
    if args.get("end"):
        q = q.filter(Transaction.date <= parse_date(args["end"], "end date"))
    search = (args.get("search") or "").strip()[:100]
    if search:
        q = q.filter(or_(Transaction.description.icontains(search, autoescape=True),
                         Category.name.icontains(search, autoescape=True)))

    if args.get("sort") == "asc":
        q = q.order_by(Transaction.date.asc(), Transaction.id.asc())
    else:
        q = q.order_by(Transaction.date.desc(), Transaction.id.desc())
    return q


# ------------------------------------------------------------- categories
@api_bp.get("/categories")
def list_categories():
    cats = (Category.query.filter_by(user_id=current_user.id)
            .order_by(Category.type, Category.name).all())
    return jsonify(categories=[c.to_dict() for c in cats])


@api_bp.post("/categories")
def create_category():
    data = _json()
    name = str(data.get("name") or "").strip()
    type_ = data.get("type")
    if not 1 <= len(name) <= 50:
        raise ValidationError("Category name must be 1–50 characters.")
    if type_ not in TRANSACTION_TYPES:
        raise ValidationError("Type must be 'income' or 'expense'.")
    exists = Category.query.filter(Category.user_id == current_user.id, Category.type == type_,
                                   func.lower(Category.name) == name.lower()).first()
    if exists:
        raise ValidationError("That category already exists.", 409)
    cat = Category(user_id=current_user.id, name=name, type=type_)
    db.session.add(cat)
    db.session.commit()
    return jsonify(category=cat.to_dict()), 201


# ----------------------------------------------------------- transactions
@api_bp.get("/transactions")
def list_transactions():
    try:
        limit = max(1, min(int(request.args.get("limit", 500)), 2000))
    except ValueError:
        raise ValidationError("Invalid limit.")
    items = filtered_transactions().limit(limit).all()
    return jsonify(transactions=[t.to_dict() for t in items], count=len(items))


@api_bp.get("/transactions/<int:tx_id>")
def get_transaction(tx_id):
    return jsonify(transaction=owned_transaction(tx_id).to_dict())


@api_bp.post("/transactions")
def create_transaction():
    fields = validate_transaction(_json())
    tx = Transaction(user_id=current_user.id, **fields)
    db.session.add(tx)
    db.session.commit()
    return jsonify(transaction=tx.to_dict()), 201


@api_bp.route("/transactions/<int:tx_id>", methods=["PUT", "PATCH"])
def update_transaction(tx_id):
    tx = owned_transaction(tx_id)
    fields = validate_transaction(_json(), existing=tx)
    for key, value in fields.items():
        setattr(tx, key, value)
    db.session.commit()
    return jsonify(transaction=tx.to_dict())


@api_bp.delete("/transactions/<int:tx_id>")
def delete_transaction(tx_id):
    tx = owned_transaction(tx_id)
    db.session.delete(tx)
    db.session.commit()
    # Balance is always computed from the stored rows, so it recalculates automatically.
    balance = _sum("income") - _sum("expense")
    return jsonify(ok=True, balance=float(balance))


@api_bp.get("/transactions/export.csv")
def export_csv():
    def cell(value):
        text = str(value)
        # Guard against spreadsheet formula injection.
        return "'" + text if text[:1] in ("=", "+", "-", "@") else text

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Date", "Type", "Category", "Description", "Amount"])
    for t in filtered_transactions().all():
        writer.writerow([t.date.isoformat(), t.type, cell(t.category.name), cell(t.description), f"{t.amount:.2f}"])
    return Response(buf.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": f"attachment; filename=spendwise-{date.today()}.csv"})


# ---------------------------------------------------------------- summary
@api_bp.get("/summary")
def summary():
    start, end, month = month_range(request.args.get("month"))
    uid = current_user.id

    total_income, total_expense = _sum("income"), _sum("expense")
    month_income, month_expense = _sum("income", start, end), _sum("expense", start, end)

    by_category = (
        db.session.query(Category.name, func.sum(Transaction.amount))
        .join(Transaction, Transaction.category_id == Category.id)
        .filter(Transaction.user_id == uid, Transaction.type == "expense",
                Transaction.date >= start, Transaction.date < end)
        .group_by(Category.name)
        .order_by(func.sum(Transaction.amount).desc())
        .all()
    )

        # Chart always ends at the user's latest transaction month,
    # so it doesn't move when the month picker changes.
    latest = (db.session.query(func.max(Transaction.date))
              .filter(Transaction.user_id == uid).scalar())
    anchor = date(latest.year, latest.month, 1) if latest else date.today().replace(day=1)

    trend = []
    for offset in range(-5, 1):
        m_start = shift_month(anchor, offset)
        m_end = shift_month(anchor, offset + 1)
        trend.append({
            "month": f"{m_start.year:04d}-{m_start.month:02d}",
            "income": float(_sum("income", m_start, m_end)),
            "expense": float(_sum("expense", m_start, m_end)),
        })

    budget = Budget.query.filter_by(user_id=uid, month=month).first()
    budget_info = None
    if budget:
        budget_info = {
            "amount": float(budget.amount),
            "spent": float(month_expense),
            "remaining": float(budget.amount - month_expense),
        }

    return jsonify(
        month=month,
        currency=current_user.currency,
        balance=float(total_income - total_expense),
        total_income=float(total_income),
        total_expense=float(total_expense),
        month_income=float(month_income),
        month_expense=float(month_expense),
        month_net=float(month_income - month_expense),
        by_category=[{"category": n, "amount": float(a)} for n, a in by_category],
        trend=trend,
        budget=budget_info,
    )


# ----------------------------------------------------------------- budget
@api_bp.put("/budget")
def set_budget():
    data = _json()
    _, _, month = month_range(data.get("month"))
    amount = parse_amount(data.get("amount", 0), allow_zero=True)
    budget = Budget.query.filter_by(user_id=current_user.id, month=month).first()
    if amount == 0:
        if budget:
            db.session.delete(budget)
    elif budget:
        budget.amount = amount
    else:
        db.session.add(Budget(user_id=current_user.id, month=month, amount=amount))
    db.session.commit()
    return jsonify(ok=True, month=month, amount=float(amount))
