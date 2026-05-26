-- =============================================================
--  Inventory Management System — MySQL Schema
--  Reflects migrations 0001 → 0012 (current live state)
--
--  Application tables : 15  (down from 22 in earlier drafts)
--  Removed / merged   : inventory_receiving, inventory_receivingitem,
--                       inventory_lease  → folded into purchaseorder
--                       and sale respectively (migration 0011)
--
--  Engine  : InnoDB
--  Charset : utf8mb4
--  Collation: utf8mb4_unicode_ci
-- =============================================================

CREATE DATABASE IF NOT EXISTS inventory_db
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE inventory_db;

-- =============================================================
-- SECTION 1 — DJANGO FRAMEWORK TABLES  (10 tables, not counted)
-- =============================================================

CREATE TABLE IF NOT EXISTS django_migrations (
    id      BIGINT       NOT NULL AUTO_INCREMENT PRIMARY KEY,
    app     VARCHAR(255) NOT NULL,
    name    VARCHAR(255) NOT NULL,
    applied DATETIME(6)  NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS django_content_type (
    id        INT          NOT NULL AUTO_INCREMENT PRIMARY KEY,
    app_label VARCHAR(100) NOT NULL,
    model     VARCHAR(100) NOT NULL,
    UNIQUE KEY uq_content_type (app_label, model)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS auth_permission (
    id              INT          NOT NULL AUTO_INCREMENT PRIMARY KEY,
    name            VARCHAR(255) NOT NULL,
    content_type_id INT          NOT NULL,
    codename        VARCHAR(100) NOT NULL,
    UNIQUE KEY uq_permission (content_type_id, codename),
    CONSTRAINT fk_permission_content_type
        FOREIGN KEY (content_type_id) REFERENCES django_content_type (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS auth_group (
    id   INT          NOT NULL AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(150) NOT NULL UNIQUE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS auth_group_permissions (
    id            BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    group_id      INT    NOT NULL,
    permission_id INT    NOT NULL,
    UNIQUE KEY uq_group_permission (group_id, permission_id),
    CONSTRAINT fk_gp_group      FOREIGN KEY (group_id)      REFERENCES auth_group      (id),
    CONSTRAINT fk_gp_permission FOREIGN KEY (permission_id) REFERENCES auth_permission (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS auth_user (
    id           INT          NOT NULL AUTO_INCREMENT PRIMARY KEY,
    password     VARCHAR(128) NOT NULL,
    last_login   DATETIME(6)  NULL,
    is_superuser TINYINT(1)   NOT NULL DEFAULT 0,
    username     VARCHAR(150) NOT NULL UNIQUE,
    first_name   VARCHAR(150) NOT NULL DEFAULT '',
    last_name    VARCHAR(150) NOT NULL DEFAULT '',
    email        VARCHAR(254) NOT NULL DEFAULT '',
    is_staff     TINYINT(1)   NOT NULL DEFAULT 0,
    is_active    TINYINT(1)   NOT NULL DEFAULT 1,
    date_joined  DATETIME(6)  NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS auth_user_groups (
    id       BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    user_id  INT    NOT NULL,
    group_id INT    NOT NULL,
    UNIQUE KEY uq_user_group (user_id, group_id),
    CONSTRAINT fk_ug_user  FOREIGN KEY (user_id)  REFERENCES auth_user  (id),
    CONSTRAINT fk_ug_group FOREIGN KEY (group_id) REFERENCES auth_group (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS auth_user_user_permissions (
    id            BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    user_id       INT    NOT NULL,
    permission_id INT    NOT NULL,
    UNIQUE KEY uq_user_permission (user_id, permission_id),
    CONSTRAINT fk_up_user       FOREIGN KEY (user_id)       REFERENCES auth_user       (id),
    CONSTRAINT fk_up_permission FOREIGN KEY (permission_id) REFERENCES auth_permission (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS django_session (
    session_key  VARCHAR(40) NOT NULL PRIMARY KEY,
    session_data LONGTEXT    NOT NULL,
    expire_date  DATETIME(6) NOT NULL,
    INDEX idx_session_expire (expire_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS django_admin_log (
    id              INT                NOT NULL AUTO_INCREMENT PRIMARY KEY,
    action_time     DATETIME(6)        NOT NULL,
    object_id       LONGTEXT           NULL,
    object_repr     VARCHAR(200)       NOT NULL,
    action_flag     SMALLINT UNSIGNED  NOT NULL,
    change_message  LONGTEXT           NOT NULL,
    content_type_id INT                NULL,
    user_id         INT                NOT NULL,
    CONSTRAINT fk_adminlog_content_type FOREIGN KEY (content_type_id) REFERENCES django_content_type (id),
    CONSTRAINT fk_adminlog_user         FOREIGN KEY (user_id)         REFERENCES auth_user           (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- =============================================================
-- SECTION 2 — APPLICATION TABLES  (15 tables)
-- =============================================================
-- Table count
--   1.  inventory_category
--   2.  inventory_supplier
--   3.  inventory_product
--   4.  inventory_inventorytransaction
--   5.  inventory_store
--   6.  inventory_customer
--   7.  inventory_purchaseorder        ← goods-receipt merged in (was Receiving)
--   8.  inventory_purchaseorderitem    ← received_qty added
--   9.  inventory_sale                 ← lease + approval fields merged in
--  10.  inventory_saleitem             ← discount added
--  11.  inventory_return
--  12.  inventory_returnitem
--  13.  inventory_message
--  14.  inventory_account
--  15.  inventory_voucher
--  16.  inventory_voucherentry         ← sub-table of voucher (counted together)
--  17.  inventory_systemsettings
--  18.  inventory_useractivitylog
--  19.  inventory_userprofile
-- =============================================================

-- -------------------------------------------------------------
-- 1. Category
--    Groups products into logical families (e.g. Electronics).
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS inventory_category (
    id          BIGINT       NOT NULL AUTO_INCREMENT PRIMARY KEY,
    name        VARCHAR(100) NOT NULL UNIQUE,
    description LONGTEXT     NOT NULL DEFAULT '',
    created_at  DATETIME(6)  NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -------------------------------------------------------------
-- 2. Supplier
--    Companies or individuals that supply products.
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS inventory_supplier (
    id             BIGINT       NOT NULL AUTO_INCREMENT PRIMARY KEY,
    name           VARCHAR(150) NOT NULL,
    contact_person VARCHAR(100) NOT NULL DEFAULT '',
    email          VARCHAR(254) NOT NULL DEFAULT '',
    phone          VARCHAR(20)  NOT NULL DEFAULT '',
    address        LONGTEXT     NOT NULL DEFAULT '',
    created_at     DATETIME(6)  NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- -------------------------------------------------------------
-- 3. Product
--    Stockable items sold or leased by the business.
--    stock_quantity is updated automatically by InventoryTransaction.
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS inventory_product (
    id                  BIGINT        NOT NULL AUTO_INCREMENT PRIMARY KEY,
    name                VARCHAR(200)  NOT NULL,
    sku                 VARCHAR(50)   NOT NULL UNIQUE,
    description         LONGTEXT      NOT NULL DEFAULT '',
    price               DECIMAL(10,2) NOT NULL,
    cost_price          DECIMAL(10,2) NOT NULL DEFAULT 0.00
                        COMMENT 'Purchase cost; used for profit/valuation reports',
    stock_quantity      INT UNSIGNED  NOT NULL DEFAULT 0,
    low_stock_threshold INT UNSIGNED  NOT NULL DEFAULT 10
                        COMMENT 'Alert fires when stock falls to or below this value',
    reorder_level       INT UNSIGNED  NOT NULL DEFAULT 5
                        COMMENT 'Suggested reorder trigger point',
    image               VARCHAR(100)  NULL,
    created_at          DATETIME(6)   NOT NULL,
    updated_at          DATETIME(6)   NOT NULL,
    category_id         BIGINT        NULL,
    supplier_id         BIGINT        NULL,
    CONSTRAINT fk_product_category FOREIGN KEY (category_id) REFERENCES inventory_category (id) ON DELETE SET NULL,
    CONSTRAINT fk_product_supplier FOREIGN KEY (supplier_id) REFERENCES inventory_supplier (id) ON DELETE SET NULL,
    INDEX idx_product_sku  (sku),
    INDEX idx_product_name (name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -------------------------------------------------------------
-- 4. InventoryTransaction
--    Audit log of every stock movement (restock, sale, return,
--    damage, manual adjustment).  save() auto-adjusts stock_quantity.
--    quantity > 0 = stock added; quantity < 0 = stock removed.
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS inventory_inventorytransaction (
    id               BIGINT      NOT NULL AUTO_INCREMENT PRIMARY KEY,
    transaction_type VARCHAR(10) NOT NULL
                     COMMENT 'RESTOCK | SALE | RETURN | DAMAGE | ADJUST',
    quantity         INT         NOT NULL
                     COMMENT 'Positive = added, negative = removed',
    notes            LONGTEXT    NOT NULL DEFAULT '',
    created_at       DATETIME(6) NOT NULL,
    product_id       BIGINT      NOT NULL,
    created_by_id    INT         NULL,
    CONSTRAINT fk_invtx_product    FOREIGN KEY (product_id)    REFERENCES inventory_product (id) ON DELETE CASCADE,
    CONSTRAINT fk_invtx_created_by FOREIGN KEY (created_by_id) REFERENCES auth_user         (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- -------------------------------------------------------------
-- 5. Store
--    Physical or virtual location where stock is held / sales made.
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS inventory_store (
    id         BIGINT       NOT NULL AUTO_INCREMENT PRIMARY KEY,
    name       VARCHAR(150) NOT NULL,
    address    LONGTEXT     NOT NULL DEFAULT '',
    phone      VARCHAR(20)  NOT NULL DEFAULT '',
    email      VARCHAR(254) NOT NULL DEFAULT '',
    is_active  TINYINT(1)   NOT NULL DEFAULT 1,
    created_at DATETIME(6)  NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -------------------------------------------------------------
-- 6. Customer
--    Person or organisation that buys from the business.
--    credit_limit  : max outstanding balance before blocking credit sales.
--    loyalty_points: accumulated reward points redeemable for discounts.
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS inventory_customer (
    id             BIGINT        NOT NULL AUTO_INCREMENT PRIMARY KEY,
    name           VARCHAR(150)  NOT NULL,
    email          VARCHAR(254)  NULL UNIQUE,
    phone          VARCHAR(20)   NOT NULL DEFAULT '',
    address        LONGTEXT      NOT NULL DEFAULT '',
    credit_limit   DECIMAL(12,2) NOT NULL DEFAULT 0.00,
    loyalty_points INT UNSIGNED  NOT NULL DEFAULT 0,
    created_at     DATETIME(6)   NOT NULL,
    INDEX idx_customer_name  (name),
    INDEX idx_customer_phone (phone)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- -------------------------------------------------------------
-- 7. PurchaseOrder
--    Order placed with a supplier to restock products.
--    Workflow: DRAFT → ORDERED → RECEIVED (or CANCELLED)
--
--    Goods-receipt data (previously a separate Receiving table)
--    is stored directly here (is_received, received_date, etc.)
--    eliminating the need for inventory_receiving.
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS inventory_purchaseorder (
    id              BIGINT      NOT NULL AUTO_INCREMENT PRIMARY KEY,
    status          VARCHAR(10) NOT NULL DEFAULT 'DRAFT'
                    COMMENT 'DRAFT | ORDERED | RECEIVED | CANCELLED',
    order_date      DATE        NOT NULL,
    expected_date   DATE        NULL,
    notes           LONGTEXT    NOT NULL DEFAULT '',
    -- Goods-receipt fields (merged from former Receiving table)
    is_received     TINYINT(1)  NOT NULL DEFAULT 0
                    COMMENT 'Set to 1 once goods are physically received',
    received_date   DATE        NULL,
    receiving_notes LONGTEXT    NOT NULL DEFAULT '',
    created_at      DATETIME(6) NOT NULL,
    supplier_id     BIGINT      NULL,
    store_id        BIGINT      NULL,
    created_by_id   INT         NULL,
    received_by_id  INT         NULL,
    CONSTRAINT fk_po_supplier    FOREIGN KEY (supplier_id)    REFERENCES inventory_supplier (id) ON DELETE SET NULL,
    CONSTRAINT fk_po_store       FOREIGN KEY (store_id)       REFERENCES inventory_store    (id) ON DELETE SET NULL,
    CONSTRAINT fk_po_created_by  FOREIGN KEY (created_by_id)  REFERENCES auth_user          (id) ON DELETE SET NULL,
    CONSTRAINT fk_po_received_by FOREIGN KEY (received_by_id) REFERENCES auth_user          (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -------------------------------------------------------------
-- 8. PurchaseOrderItem
--    One product line on a Purchase Order.
--    received_qty tracks actual units received (may differ from
--    ordered quantity — replaces the old ReceivingItem table).
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS inventory_purchaseorderitem (
    id           BIGINT        NOT NULL AUTO_INCREMENT PRIMARY KEY,
    quantity     INT UNSIGNED  NOT NULL DEFAULT 1,
    unit_cost    DECIMAL(10,2) NOT NULL,
    received_qty INT UNSIGNED  NOT NULL DEFAULT 0
                 COMMENT 'Actual units received; may differ from ordered quantity',
    order_id     BIGINT        NOT NULL,
    product_id   BIGINT        NOT NULL,
    CONSTRAINT fk_poi_order   FOREIGN KEY (order_id)   REFERENCES inventory_purchaseorder (id) ON DELETE CASCADE,
    CONSTRAINT fk_poi_product FOREIGN KEY (product_id) REFERENCES inventory_product       (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- -------------------------------------------------------------
-- 9. Sale
--    Unified table for sales AND lease agreements (sale_type).
--
--    sale_type = 'SALE'  : Normal product sale; stock deducted on COMPLETED.
--    sale_type = 'LEASE' : Time-based rental; lease_end_date, daily_rate,
--                          and lease_status carry rental-specific data.
--                          (Previously a separate inventory_lease table.)
--
--    Approval workflow: sales above APPROVAL_THRESHOLD (50 000) are held
--    at PENDING_APPROVAL until a manager approves them.
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS inventory_sale (
    id          BIGINT      NOT NULL AUTO_INCREMENT PRIMARY KEY,
    sale_type   VARCHAR(5)  NOT NULL DEFAULT 'SALE'
                COMMENT 'SALE | LEASE',
    status      VARCHAR(20) NOT NULL DEFAULT 'COMPLETED'
                COMMENT 'PENDING | PENDING_APPROVAL | COMPLETED | CANCELLED',
    sale_date   DATE        NOT NULL,
    notes       LONGTEXT    NOT NULL DEFAULT '',
    -- Approval fields (added migration 0010)
    approved_at DATETIME(6) NULL,
    created_at  DATETIME(6) NOT NULL,
    -- Lease-specific fields (null for normal sales; merged from Lease table)
    lease_end_date DATE          NULL,
    daily_rate     DECIMAL(10,2) NULL,
    lease_status   VARCHAR(10)   NULL
                   COMMENT 'ACTIVE | RETURNED | OVERDUE | CANCELLED',
    customer_id    BIGINT        NULL,
    store_id       BIGINT        NULL,
    created_by_id  INT           NULL,
    approved_by_id INT           NULL,
    CONSTRAINT fk_sale_customer    FOREIGN KEY (customer_id)    REFERENCES inventory_customer (id) ON DELETE SET NULL,
    CONSTRAINT fk_sale_store       FOREIGN KEY (store_id)       REFERENCES inventory_store    (id) ON DELETE SET NULL,
    CONSTRAINT fk_sale_created_by  FOREIGN KEY (created_by_id)  REFERENCES auth_user          (id) ON DELETE SET NULL,
    CONSTRAINT fk_sale_approved_by FOREIGN KEY (approved_by_id) REFERENCES auth_user          (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -------------------------------------------------------------
-- 10. SaleItem
--     One product line within a Sale.
--     discount is a percentage (0–100); subtotal = price × qty × (1 - disc/100).
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS inventory_saleitem (
    id         BIGINT        NOT NULL AUTO_INCREMENT PRIMARY KEY,
    quantity   INT UNSIGNED  NOT NULL DEFAULT 1,
    unit_price DECIMAL(10,2) NOT NULL,
    discount   DECIMAL(5,2)  NOT NULL DEFAULT 0.00
               COMMENT 'Discount percentage 0–100',
    sale_id    BIGINT        NOT NULL,
    product_id BIGINT        NOT NULL,
    CONSTRAINT fk_saleitem_sale    FOREIGN KEY (sale_id)    REFERENCES inventory_sale    (id) ON DELETE CASCADE,
    CONSTRAINT fk_saleitem_product FOREIGN KEY (product_id) REFERENCES inventory_product (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- -------------------------------------------------------------
-- 11. Return
--     Records a product return — from a customer (refund/exchange)
--     or back to a supplier (defective/excess stock).
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS inventory_return (
    id            BIGINT      NOT NULL AUTO_INCREMENT PRIMARY KEY,
    return_type   VARCHAR(10) NOT NULL DEFAULT 'CUSTOMER'
                  COMMENT 'CUSTOMER | SUPPLIER',
    return_date   DATE        NOT NULL,
    notes         LONGTEXT    NOT NULL DEFAULT '',
    created_at    DATETIME(6) NOT NULL,
    sale_id       BIGINT      NULL
                  COMMENT 'Original sale reference (customer returns only)',
    customer_id   BIGINT      NULL,
    supplier_id   BIGINT      NULL,
    created_by_id INT         NULL,
    CONSTRAINT fk_return_sale       FOREIGN KEY (sale_id)       REFERENCES inventory_sale     (id) ON DELETE SET NULL,
    CONSTRAINT fk_return_customer   FOREIGN KEY (customer_id)   REFERENCES inventory_customer (id) ON DELETE SET NULL,
    CONSTRAINT fk_return_supplier   FOREIGN KEY (supplier_id)   REFERENCES inventory_supplier (id) ON DELETE SET NULL,
    CONSTRAINT fk_return_created_by FOREIGN KEY (created_by_id) REFERENCES auth_user          (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -------------------------------------------------------------
-- 12. ReturnItem
--     One product line within a Return record.
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS inventory_returnitem (
    id         BIGINT       NOT NULL AUTO_INCREMENT PRIMARY KEY,
    quantity   INT UNSIGNED NOT NULL DEFAULT 1,
    reason     VARCHAR(200) NOT NULL DEFAULT '',
    ret_id     BIGINT       NOT NULL,
    product_id BIGINT       NOT NULL,
    CONSTRAINT fk_retitem_return  FOREIGN KEY (ret_id)     REFERENCES inventory_return   (id) ON DELETE CASCADE,
    CONSTRAINT fk_retitem_product FOREIGN KEY (product_id) REFERENCES inventory_product  (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -------------------------------------------------------------
-- 13. Message
--     Internal messaging between system users.
--     is_read drives the unread-count badge on the topbar.
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS inventory_message (
    id           BIGINT       NOT NULL AUTO_INCREMENT PRIMARY KEY,
    subject      VARCHAR(200) NOT NULL,
    body         LONGTEXT     NOT NULL,
    is_read      TINYINT(1)   NOT NULL DEFAULT 0,
    created_at   DATETIME(6)  NOT NULL,
    sender_id    INT          NOT NULL,
    recipient_id INT          NOT NULL,
    CONSTRAINT fk_message_sender    FOREIGN KEY (sender_id)    REFERENCES auth_user (id) ON DELETE CASCADE,
    CONSTRAINT fk_message_recipient FOREIGN KEY (recipient_id) REFERENCES auth_user (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- -------------------------------------------------------------
-- 14. Account  (Chart of Accounts)
--     Hierarchical tree of financial accounts.
--     Balance rule: ASSET/EXPENSE → debits − credits
--                   LIABILITY/EQUITY/INCOME → credits − debits
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS inventory_account (
    id           BIGINT       NOT NULL AUTO_INCREMENT PRIMARY KEY,
    code         VARCHAR(20)  NOT NULL UNIQUE
                 COMMENT 'e.g. 1001 — used for ordering and display',
    name         VARCHAR(150) NOT NULL,
    account_type VARCHAR(10)  NOT NULL
                 COMMENT 'ASSET | LIABILITY | EQUITY | INCOME | EXPENSE',
    description  LONGTEXT     NOT NULL DEFAULT '',
    is_active    TINYINT(1)   NOT NULL DEFAULT 1,
    created_at   DATETIME(6)  NOT NULL,
    parent_id    BIGINT       NULL
                 COMMENT 'Self-referential FK for account hierarchy',
    CONSTRAINT fk_account_parent FOREIGN KEY (parent_id) REFERENCES inventory_account (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -------------------------------------------------------------
-- 15. Voucher
--     Financial document recording one or more accounting entries.
--     Types: DEBIT (payment out) | CREDIT (payment in) |
--            CONTRA (cash transfer) | JOURNAL (adjustment)
--     A voucher is balanced when SUM(debit) = SUM(credit).
--     Workflow: DRAFT → PENDING → APPROVED | REJECTED
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS inventory_voucher (
    id             BIGINT       NOT NULL AUTO_INCREMENT PRIMARY KEY,
    voucher_type   VARCHAR(10)  NOT NULL
                   COMMENT 'DEBIT | CREDIT | CONTRA | JOURNAL',
    voucher_number VARCHAR(30)  NOT NULL UNIQUE,
    date           DATE         NOT NULL,
    description    LONGTEXT     NOT NULL DEFAULT '',
    status         VARCHAR(10)  NOT NULL DEFAULT 'DRAFT'
                   COMMENT 'DRAFT | PENDING | APPROVED | REJECTED',
    approved_at    DATETIME(6)  NULL,
    created_at     DATETIME(6)  NOT NULL,
    created_by_id  INT          NULL,
    approved_by_id INT          NULL,
    CONSTRAINT fk_voucher_created_by  FOREIGN KEY (created_by_id)  REFERENCES auth_user (id) ON DELETE SET NULL,
    CONSTRAINT fk_voucher_approved_by FOREIGN KEY (approved_by_id) REFERENCES auth_user (id) ON DELETE SET NULL,
    INDEX idx_voucher_number (voucher_number)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- VoucherEntry — sub-table of Voucher (counted together as table 15)
-- Each entry affects one Account; a balanced voucher has ≥2 entries
-- where SUM(debit) = SUM(credit).
CREATE TABLE IF NOT EXISTS inventory_voucherentry (
    id         BIGINT        NOT NULL AUTO_INCREMENT PRIMARY KEY,
    debit      DECIMAL(12,2) NOT NULL DEFAULT 0.00,
    credit     DECIMAL(12,2) NOT NULL DEFAULT 0.00,
    narration  VARCHAR(200)  NOT NULL DEFAULT '',
    voucher_id BIGINT        NOT NULL,
    account_id BIGINT        NOT NULL,
    CONSTRAINT fk_ventry_voucher  FOREIGN KEY (voucher_id) REFERENCES inventory_voucher (id) ON DELETE CASCADE,
    CONSTRAINT fk_ventry_account  FOREIGN KEY (account_id) REFERENCES inventory_account (id) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- =============================================================
-- SECTION 3 — CONFIGURATION & USER TABLES
-- =============================================================

-- -------------------------------------------------------------
-- SystemSettings  (singleton — always pk = 1)
--     Application-wide configuration: company identity,
--     localisation, finance, stock thresholds, theme, SMTP.
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS inventory_systemsettings (
    id                          BIGINT        NOT NULL AUTO_INCREMENT PRIMARY KEY,
    -- Company identity
    app_title                   VARCHAR(150)  NOT NULL DEFAULT 'Inventory Manager',
    company_name                VARCHAR(100)  NOT NULL DEFAULT 'My Company',
    company_address             LONGTEXT      NOT NULL DEFAULT '',
    company_email               VARCHAR(254)  NOT NULL DEFAULT '',
    company_phone               VARCHAR(20)   NOT NULL DEFAULT '',
    company_logo                VARCHAR(100)  NULL,
    favicon                     VARCHAR(100)  NULL,
    -- Localisation
    language                    VARCHAR(10)   NOT NULL DEFAULT 'en'
                                COMMENT 'en | ar | fr | es | de | am',
    timezone                    VARCHAR(50)   NOT NULL DEFAULT 'UTC',
    date_format                 VARCHAR(20)   NOT NULL DEFAULT '%Y-%m-%d',
    -- Finance
    currency_symbol             VARCHAR(5)    NOT NULL DEFAULT '$',
    currency_code               VARCHAR(5)    NOT NULL DEFAULT 'USD',
    tax_rate                    DECIMAL(5,2)  NOT NULL DEFAULT 0.00,
    -- Stock
    low_stock_default_threshold INT UNSIGNED  NOT NULL DEFAULT 10,
    -- Theme
    theme_color                 VARCHAR(20)   NOT NULL DEFAULT '#3a7bd5',
    sidebar_dark                TINYINT(1)    NOT NULL DEFAULT 1,
    -- Email / SMTP
    email_notifications         TINYINT(1)    NOT NULL DEFAULT 0,
    email_from                  VARCHAR(254)  NOT NULL DEFAULT '',
    smtp_host                   VARCHAR(100)  NOT NULL DEFAULT '',
    smtp_port                   INT UNSIGNED  NOT NULL DEFAULT 587,
    smtp_user                   VARCHAR(100)  NOT NULL DEFAULT '',
    smtp_password               VARCHAR(100)  NOT NULL DEFAULT '',
    smtp_use_tls                TINYINT(1)    NOT NULL DEFAULT 1
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -------------------------------------------------------------
-- UserActivityLog
--     Audit trail of significant user actions with IP address.
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS inventory_useractivitylog (
    id         BIGINT       NOT NULL AUTO_INCREMENT PRIMARY KEY,
    action     VARCHAR(200) NOT NULL,
    ip_address VARCHAR(39)  NULL,
    created_at DATETIME(6)  NOT NULL,
    user_id    INT          NOT NULL,
    CONSTRAINT fk_actlog_user FOREIGN KEY (user_id) REFERENCES auth_user (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -------------------------------------------------------------
-- UserProfile
--     Extends auth_user with avatar, phone, bio, and per-user
--     overrides for language and UI theme (migration 0011).
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS inventory_userprofile (
    id        BIGINT       NOT NULL AUTO_INCREMENT PRIMARY KEY,
    avatar    VARCHAR(100) NULL,
    phone     VARCHAR(20)  NOT NULL DEFAULT '',
    bio       LONGTEXT     NOT NULL DEFAULT '',
    language  VARCHAR(10)  NOT NULL DEFAULT ''
              COMMENT 'Per-user language override; empty = use system default',
    ui_theme  VARCHAR(10)  NOT NULL DEFAULT ''
              COMMENT 'Per-user theme override: light | dark | empty = system default',
    user_id   INT          NOT NULL UNIQUE,
    CONSTRAINT fk_userprofile_user FOREIGN KEY (user_id) REFERENCES auth_user (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- =============================================================
-- END OF SCHEMA
-- Total application tables : 15 domain tables
--   (inventory_receiving, inventory_receivingitem, inventory_lease
--    were eliminated by migration 0011 — their data lives inside
--    inventory_purchaseorder / inventory_purchaseorderitem / inventory_sale)
-- =============================================================
