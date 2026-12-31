
import getpass
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

print("Enter Render External Database URL:")
url = getpass.getpass("PostgreSQL URL: ").strip()

parsed = make_url(url).set(
    drivername="postgresql+psycopg2"
).update_query_dict({"sslmode": "require"})

engine = create_engine(parsed)

try:
    with engine.connect() as conn:

        print("\n--- CHECKING OBJECT NAMED username ---")

        result = conn.execute(text("""
            SELECT
                n.nspname AS schema_name,
                c.relname AS object_name,
                c.relkind AS object_type
            FROM pg_class c
            JOIN pg_namespace n
                ON n.oid = c.relnamespace
            WHERE c.relname = 'username'
            ORDER BY n.nspname;
        """))

        rows = result.fetchall()

        if rows:
            for row in rows:
                print(row)
        else:
            print("No object named username found.")

        print("\n--- EXISTING PUBLIC TABLES ---")

        result = conn.execute(text("""
            SELECT tablename
            FROM pg_tables
            WHERE schemaname = 'public'
            ORDER BY tablename;
        """))

        for row in result.fetchall():
            print(row[0])

        print("\n--- EXISTING PUBLIC INDEXES ---")

        result = conn.execute(text("""
            SELECT
                tablename,
                indexname
            FROM pg_indexes
            WHERE schemaname = 'public'
            ORDER BY tablename, indexname;
        """))

        for row in result.fetchall():
            print(row)

finally:
    engine.dispose()
