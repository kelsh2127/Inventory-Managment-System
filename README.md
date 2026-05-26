# Gihon Ethiopia — Inventory Management System

A Django-based inventory management system with MySQL, role-based access control, accounting, and dark/light mode UI.

---

## Quick Start

### 1. Clone and install dependencies
```bash
git clone <your-repo-url>
cd inventory_system
pip install -r requirements.txt
```

### 2. Configure environment
```bash
cp .env.example .env
```
Edit `.env` and fill in your real values (database credentials, secret key).

### 3. Create MySQL database
```sql
CREATE DATABASE inventory_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

### 4. Run migrations
```bash
python manage.py migrate
```

### 5. Seed demo data
```bash
python manage.py seed_data
```

### 6. Start server
```bash
python manage.py runserver
```

Visit: http://127.0.0.1:8000

---

## Default Demo Users (seed_data only — change in production)

| Username | Password | Role |
|----------|----------|------|
| admin | admin123 | Superuser / Manager |
| manager | pass1234 | Manager |
| sales | pass1234 | Sales Officer |

> ⚠️ These are demo credentials for local development only. Change all passwords before deploying to production.

---

## Features

### Modules
| # | Module | Description |
|---|--------|-------------|
| 1 | Dashboard | KPIs, charts, top customers, alerts |
| 2 | Products | SKU, categories, stock levels, low-stock alerts |
| 3 | Stock Management | Adjust stock, transaction history |
| 4 | Purchase Orders | Draft → Ordered → Received workflow (goods receipt built-in) |
| 5 | Sales / POS | Point-of-sale, invoice, approval workflow |
| 6 | Leases | Time-based rentals with daily rate tracking |
| 7 | Returns | Customer & supplier returns |
| 8 | Customers | Credit limit, loyalty points, purchase history |
| 9 | Suppliers | Contact management |
| 10 | Stores | Multi-store support |
| 11 | Accounts | Chart of Accounts, Debit/Credit/Contra/Journal Vouchers |
| 12 | Reports | Sales, Inventory, Purchases, Stock Movement (PDF & Excel) |
| 13 | Messages | Internal inbox/sent/compose |
| 14 | Users | Add, edit, roles, activity log |
| 15 | Settings | Company info, currency, tax, theme, SMTP email |
| 16 | Backup | mysqldump-based database backup |

### Technical Highlights
- **MySQL** with `CONN_MAX_AGE=60` persistent connections
- **django-environ** — all secrets in `.env`, never in code
- **Role-based access** — Manager and Sales Officer roles via Django Groups
- **Atomic transactions** — all sales and stock operations wrapped in `transaction.atomic()`
- **Audit logging** — user actions logged with IP address
- **Dark / Light mode** — persisted in localStorage
- **Global search** — live search across products, customers, sales, suppliers
- **RTL support** — Arabic layout with Cairo font
- **Amharic support** — Noto Sans Ethiopic font
- **PDF & Excel exports** — ReportLab + openpyxl

---

## Project Structure

```
inventory_system/
├── .env                        # Secrets — NOT committed (see .env.example)
├── .env.example                # Template — safe to commit
├── .gitignore
├── manage.py
├── requirements.txt
├── schema.sql                  # Database schema reference
├── inventory/
│   ├── models.py               # All database models
│   ├── views.py                # All views
│   ├── urls.py                 # URL patterns
│   ├── forms.py                # All forms
│   ├── middleware.py           # Language, timezone, SMTP sync
│   ├── context_processors.py  # Global template context
│   ├── mixins.py               # RBAC decorators
│   ├── email_utils.py          # Email notification helpers
│   ├── export_utils.py         # PDF/Excel export helpers
│   ├── management/commands/
│   │   ├── seed_data.py        # Demo data seeder
│   │   └── seed_roles.py       # Role/group seeder
│   └── templates/inventory/   # All HTML templates
└── inventory_system/
    ├── settings.py             # Django settings (reads from .env)
    └── urls.py
```

---

## Environment Variables

See `.env.example` for all required variables:

| Variable | Description |
|----------|-------------|
| `SECRET_KEY` | Django secret key — generate with `python -c "import secrets; print(secrets.token_urlsafe(50))"` |
| `DEBUG` | `True` for development, `False` for production |
| `ALLOWED_HOSTS` | Comma-separated list of allowed hostnames |
| `DB_NAME` | MySQL database name |
| `DB_USER` | MySQL username |
| `DB_PASSWORD` | MySQL password |
| `DB_HOST` | MySQL host (default: `localhost`) |
| `DB_PORT` | MySQL port (default: `3306`) |

---

## Production Checklist

- [ ] Set `DEBUG=False` in `.env`
- [ ] Set `ALLOWED_HOSTS` to your domain
- [ ] Set a strong `DB_PASSWORD`
- [ ] Generate a new `SECRET_KEY`
- [ ] Run `python manage.py collectstatic`
- [ ] Change all default user passwords
- [ ] Configure SMTP settings in Application Settings
