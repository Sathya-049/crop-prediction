
import psycopg2
from getpass import getpass

url = getpass("Paste Render External Database URL: ")

conn = psycopg2.connect(url, sslmode="require")
cur = conn.cursor()

sql = """
ALTER TABLE profit_predictions
ADD COLUMN IF NOT EXISTS cost_a2_fl NUMERIC(14,2),
ADD COLUMN IF NOT EXISTS cost_c2 NUMERIC(14,2),
ADD COLUMN IF NOT EXISTS production_cost NUMERIC(14,2),
ADD COLUMN IF NOT EXISTS support_price NUMERIC(14,2),
ADD COLUMN IF NOT EXISTS prediction INTEGER,
ADD COLUMN IF NOT EXISTS result VARCHAR(50);
"""

cur.execute(sql)
conn.commit()

print("SUCCESS: PostgreSQL table updated!")

cur.close()
conn.close()
