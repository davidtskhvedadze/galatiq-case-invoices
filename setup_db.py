import sqlite3

conn = sqlite3.connect('inventory.db')  # Persist to file so all agents can access it
cursor = conn.cursor()

cursor.execute('CREATE TABLE IF NOT EXISTS inventory (item TEXT PRIMARY KEY, stock INTEGER, unit_price REAL)')
cursor.execute("""
    INSERT OR IGNORE INTO inventory VALUES
    ('WidgetA', 15, 250.00),
    ('WidgetB', 10, 500.00),
    ('GadgetX', 5, 750.00),
    ('FakeItem', 0, NULL)
""")
conn.commit()
conn.close()