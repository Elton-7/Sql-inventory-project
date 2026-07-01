import sqlite3, random, os
from datetime import date, timedelta

random.seed(11)
DB_PATH = "/home/claude/sql_project/inventory.db"
if os.path.exists(DB_PATH):
    os.remove(DB_PATH)

conn = sqlite3.connect(DB_PATH)
cur = conn.cursor()
cur.executescript("PRAGMA foreign_keys = ON;")

# ----------------------------------------------------------------------
# SCHEMA
# ----------------------------------------------------------------------
schema_sql = """
DROP TABLE IF EXISTS stock_transactions;
DROP TABLE IF EXISTS stock;
DROP TABLE IF EXISTS products;
DROP TABLE IF EXISTS suppliers;
DROP TABLE IF EXISTS categories;
DROP TABLE IF EXISTS warehouses;

CREATE TABLE categories (
    category_id     INTEGER PRIMARY KEY,
    name            TEXT NOT NULL UNIQUE
);

CREATE TABLE suppliers (
    supplier_id     INTEGER PRIMARY KEY,
    name            TEXT NOT NULL,
    region          TEXT NOT NULL,
    contact_email   TEXT NOT NULL
);

CREATE TABLE warehouses (
    warehouse_id    INTEGER PRIMARY KEY,
    name            TEXT NOT NULL,
    region          TEXT NOT NULL
);

CREATE TABLE products (
    product_id      INTEGER PRIMARY KEY,
    name            TEXT NOT NULL,
    category_id     INTEGER NOT NULL REFERENCES categories(category_id),
    supplier_id     INTEGER NOT NULL REFERENCES suppliers(supplier_id),
    unit_cost       REAL NOT NULL,
    reorder_level   INTEGER NOT NULL   -- minimum qty before a reorder is triggered
);

CREATE TABLE stock (
    product_id      INTEGER NOT NULL REFERENCES products(product_id),
    warehouse_id    INTEGER NOT NULL REFERENCES warehouses(warehouse_id),
    quantity_on_hand INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (product_id, warehouse_id)
);

CREATE TABLE stock_transactions (
    transaction_id  INTEGER PRIMARY KEY,
    product_id      INTEGER NOT NULL REFERENCES products(product_id),
    warehouse_id    INTEGER NOT NULL REFERENCES warehouses(warehouse_id),
    change_qty      INTEGER NOT NULL,      -- positive = restock, negative = sale/adjustment
    transaction_type TEXT NOT NULL CHECK (transaction_type IN ('restock','sale','adjustment')),
    transaction_date TEXT NOT NULL
);
"""
cur.executescript(schema_sql)

# ----------------------------------------------------------------------
# SEED DATA
# ----------------------------------------------------------------------
categories = ["Electronics", "Clothing", "Groceries", "Home & Garden", "Sports & Outdoors"]
for i, c in enumerate(categories, start=1):
    cur.execute("INSERT INTO categories VALUES (?,?)", (i, c))

suppliers = [
    ("Nairobi Tech Distributors", "Nairobi", "sales@nairobitechdist.co.ke"),
    ("Coastal Textiles Ltd",      "Mombasa", "orders@coastaltextiles.co.ke"),
    ("Rift Valley Foods",         "Eldoret", "info@riftvalleyfoods.co.ke"),
    ("Lakeside Home Supplies",    "Kisumu",  "contact@lakesidehome.co.ke"),
    ("Highlands Sports Co.",      "Nakuru",  "sales@highlandssports.co.ke"),
]
for i, (name, region, email) in enumerate(suppliers, start=1):
    cur.execute("INSERT INTO suppliers VALUES (?,?,?,?)", (i, name, region, email))

warehouses = [("Nairobi Central", "Nairobi"), ("Mombasa Depot", "Mombasa"),
              ("Kisumu Hub", "Kisumu"), ("Eldoret Store", "Eldoret")]
for i, (name, region) in enumerate(warehouses, start=1):
    cur.execute("INSERT INTO warehouses VALUES (?,?,?)", (i, name, region))

products = [
    ("Wireless Earbuds",        1, 1, 2200,  20),
    ("Smartphone Charger",      1, 1, 650,   40),
    ("Bluetooth Speaker",       1, 1, 3400,  15),
    ("Men's Cotton T-Shirt",    2, 2, 450,   50),
    ("Women's Denim Jacket",    2, 2, 1800,  20),
    ("Kids' Sneakers",          2, 2, 1200,  25),
    ("Rice 5kg Bag",            3, 3, 620,   60),
    ("Cooking Oil 2L",          3, 3, 480,   50),
    ("Maize Flour 2kg",         3, 3, 180,   80),
    ("Garden Hose 20m",         4, 4, 1500,  15),
    ("LED Desk Lamp",           4, 4, 900,   20),
    ("Non-stick Cookware Set",  4, 4, 4200,  10),
    ("Football (size 5)",       5, 5, 1100,  20),
    ("Yoga Mat",                5, 5, 950,   25),
    ("Running Shoes",           5, 5, 3200,  15),
]
for i, (name, cat, sup, cost, reorder) in enumerate(products, start=1):
    cur.execute("INSERT INTO products VALUES (?,?,?,?,?,?)", (i, name, cat, sup, cost, reorder))

# initial stock per product per warehouse
for p in range(1, len(products) + 1):
    for w in range(1, len(warehouses) + 1):
        qty = random.randint(20, 60)
        cur.execute("INSERT INTO stock VALUES (?,?,?)", (p, w, qty))

# transactions over the last 120 days: restocks and sales
start = date.today() - timedelta(days=120)
tx_id = 1
tx_rows = []
for day_offset in range(120):
    d = start + timedelta(days=day_offset)
    n_tx = random.randint(3, 9)
    for _ in range(n_tx):
        p = random.randint(1, len(products))
        w = random.randint(1, len(warehouses))
        if random.random() < 0.15:
            change = random.randint(15, 35)          # restock (occasional, moderate size)
            ttype = "restock"
        else:
            change = -random.randint(3, 10)          # sale (frequent, gradual drawdown)
            ttype = "sale"
        tx_rows.append((tx_id, p, w, change, ttype, d.isoformat()))
        tx_id += 1

cur.executemany(
    "INSERT INTO stock_transactions VALUES (?,?,?,?,?,?)", tx_rows
)

# apply transactions to stock table so quantities reflect transaction history
for (_, p, w, change, _, _) in tx_rows:
    cur.execute("""
        UPDATE stock SET quantity_on_hand = MAX(quantity_on_hand + ?, 0)
        WHERE product_id = ? AND warehouse_id = ?
    """, (change, p, w))

conn.commit()

# write out schema.sql (clean DDL only, for the repo)
with open("/home/claude/sql_project/schema.sql", "w") as f:
    f.write(schema_sql.strip() + "\n")

# dump seed data as plain INSERT statements for the repo (reproducible)
def dump_inserts(table, cols):
    rows = cur.execute(f"SELECT {','.join(cols)} FROM {table}").fetchall()
    lines = []
    for r in rows:
        vals = ",".join(
            f"'{str(v).replace(chr(39), chr(39)+chr(39))}'" if isinstance(v, str) else str(v)
            for v in r
        )
        lines.append(f"INSERT INTO {table} ({','.join(cols)}) VALUES ({vals});")
    return "\n".join(lines)

with open("/home/claude/sql_project/seed.sql", "w") as f:
    f.write("-- Reference data\n")
    f.write(dump_inserts("categories", ["category_id", "name"]) + "\n\n")
    f.write(dump_inserts("suppliers", ["supplier_id", "name", "region", "contact_email"]) + "\n\n")
    f.write(dump_inserts("warehouses", ["warehouse_id", "name", "region"]) + "\n\n")
    f.write(dump_inserts("products", ["product_id", "name", "category_id", "supplier_id", "unit_cost", "reorder_level"]) + "\n\n")
    f.write("-- Note: stock and stock_transactions are simulated (120 days of restocks/sales)\n")
    f.write("-- and are seeded programmatically; see build_inventory_db.py in this repo.\n")

print("Schema + seed written. Rows: categories=%d suppliers=%d warehouses=%d products=%d transactions=%d" % (
    len(categories), len(suppliers), len(warehouses), len(products), len(tx_rows)
))
conn.close()
