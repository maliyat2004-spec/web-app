-- SpendWise PostgreSQL schema (reference).
-- The app creates these tables automatically on first start (db.create_all()),
-- so running this file by hand is optional.

CREATE TABLE IF NOT EXISTS users (
    id             SERIAL PRIMARY KEY,
    name           VARCHAR(80)  NOT NULL,
    email          VARCHAR(255) NOT NULL UNIQUE,
    password_hash  VARCHAR(255) NOT NULL,          -- salted scrypt hash, never the plain password
    currency       VARCHAR(3)   NOT NULL DEFAULT 'BDT',
    created_at     TIMESTAMPTZ  NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS categories (
    id       SERIAL PRIMARY KEY,
    user_id  INTEGER     NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name     VARCHAR(50) NOT NULL,
    type     VARCHAR(10) NOT NULL CHECK (type IN ('income', 'expense')),
    CONSTRAINT uq_category_user_name_type UNIQUE (user_id, name, type)
);
CREATE INDEX IF NOT EXISTS ix_categories_user_id ON categories(user_id);

CREATE TABLE IF NOT EXISTS transactions (
    id           SERIAL PRIMARY KEY,
    user_id      INTEGER        NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    category_id  INTEGER        NOT NULL REFERENCES categories(id) ON DELETE RESTRICT,
    type         VARCHAR(10)    NOT NULL CHECK (type IN ('income', 'expense')),
    amount       NUMERIC(12, 2) NOT NULL CHECK (amount > 0),
    description  VARCHAR(255)   NOT NULL DEFAULT '',
    date         DATE           NOT NULL,
    created_at   TIMESTAMPTZ    NOT NULL DEFAULT now(),
    updated_at   TIMESTAMPTZ    NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_transactions_user_date ON transactions(user_id, date);

CREATE TABLE IF NOT EXISTS budgets (
    id       SERIAL PRIMARY KEY,
    user_id  INTEGER        NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    month    VARCHAR(7)     NOT NULL,              -- 'YYYY-MM'
    amount   NUMERIC(12, 2) NOT NULL,
    CONSTRAINT uq_budget_user_month UNIQUE (user_id, month)
);
CREATE INDEX IF NOT EXISTS ix_budgets_user_id ON budgets(user_id);
