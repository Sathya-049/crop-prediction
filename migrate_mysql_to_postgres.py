
import getpass
from sqlalchemy import create_engine, MetaData, text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.types import DateTime

# =========================================
# 1. MYSQL CONNECTION
# =========================================

mysql_url = URL.create(
    drivername="mysql+mysqlconnector",
    username="root",
    password="",
    host="localhost",
    port=3306,
    database="farm_db"
)

mysql_engine = create_engine(mysql_url)
postgres_engine = None

TABLE_NAMES = [
    "admin_users",
    "crop_comparisons",
    "crop_predictions",
    "crops",
    "expenses",
    "farmers",
    "harvests",
    "market_prices",
    "profit_predictions",
    "users"
]

try:

    # =====================================
    # 2. POSTGRESQL CONNECTION
    # =====================================

    print("Enter Render External Database URL:")

    raw_url = getpass.getpass("PostgreSQL URL: ").strip()

    if not raw_url:
        raise ValueError("Database URL is empty.")

    pg_url = make_url(raw_url)

    pg_url = pg_url.set(
        drivername="postgresql+psycopg2"
    )

    pg_url = pg_url.update_query_dict(
        {"sslmode": "require"}
    )

    postgres_engine = create_engine(
        pg_url,
        pool_pre_ping=True
    )

    # =====================================
    # 3. READ MYSQL STRUCTURE
    # =====================================

    print("\nChecking MySQL database...")

    metadata = MetaData()

    metadata.reflect(
        bind=mysql_engine,
        only=TABLE_NAMES
    )

    missing = set(TABLE_NAMES) - set(metadata.tables.keys())

    if missing:
        raise RuntimeError(
            "Missing tables: " + ", ".join(sorted(missing))
        )

    print("All 10 MySQL tables found.")

    # =====================================
    # 4. CHECK DESTINATION
    # =====================================

    print("\nChecking PostgreSQL database...")

    with postgres_engine.connect() as conn:

        existing = set(
            conn.execute(
                text("""
                    SELECT tablename
                    FROM pg_tables
                    WHERE schemaname = 'public'
                """)
            ).scalars().all()
        )

    conflicts = existing.intersection(TABLE_NAMES)

    if conflicts:
        raise RuntimeError(
            "Tables already exist: "
            + ", ".join(sorted(conflicts))
            + ". Stopped to protect existing data."
        )

    # =====================================
    # 5. CONVERT MYSQL DEFAULTS
    # =====================================

    print("\nConverting defaults...")

    for table_name in TABLE_NAMES:

        table = metadata.tables[table_name]

        for column in table.columns:

            column.server_default = None

            if (
                column.name == "created_at"
                and isinstance(column.type, DateTime)
                and not column.nullable
            ):
                column.server_default = text(
                    "CURRENT_TIMESTAMP"
                )

    # =====================================
    # 6. RENAME INDEXES
    # =====================================

    print("\nRenaming indexes for PostgreSQL...")

    for table_name in TABLE_NAMES:

        table = metadata.tables[table_name]

        for index in table.indexes:

            if index.name:
                index.name = (
                    f"ix_{table_name}_{index.name}"
                )

    # =====================================
    # 7. CREATE TABLES
    # =====================================

    print("\nCreating PostgreSQL tables...")

    metadata.create_all(postgres_engine)

    print("All tables created.")

    # =====================================
    # 8. COPY RECORDS
    # =====================================

    print("\nCopying records...")

    expected_counts = {}

    for table_name in TABLE_NAMES:

        table = metadata.tables[table_name]

        with mysql_engine.connect() as source:

            records = source.execute(
                table.select()
            ).mappings().all()

        expected_counts[table_name] = len(records)

        if records:

            with postgres_engine.begin() as destination:

                for start in range(0, len(records), 500):

                    batch = records[start:start + 500]

                    destination.execute(
                        table.insert(),
                        [dict(record) for record in batch]
                    )

        print(
            f"{table_name}: {len(records)} records copied"
        )

    # =====================================
    # 9. RESET ID SEQUENCES
    # =====================================

    print("\nResetting ID sequences...")

    with postgres_engine.begin() as conn:

        for table_name in TABLE_NAMES:

            table = metadata.tables[table_name]

            if "id" not in table.columns:
                continue

            conn.execute(
                text(
                    f"""
                    SELECT setval(
                        pg_get_serial_sequence(
                            :table_name,
                            'id'
                        ),
                        COALESCE(
                            (SELECT MAX(id)
                             FROM public."{table_name}"),
                            1
                        ),
                        EXISTS(
                            SELECT 1
                            FROM public."{table_name}"
                        )
                    )
                    """
                ),
                {
                    "table_name": f'public."{table_name}"'
                }
            )

    # =====================================
    # 10. VERIFY DATA
    # =====================================

    print("\nVerifying records...")

    total_records = 0

    with postgres_engine.connect() as conn:

        for table_name in TABLE_NAMES:

            actual = conn.execute(
                text(
                    f'SELECT COUNT(*) FROM public."{table_name}"'
                )
            ).scalar_one()

            expected = expected_counts[table_name]

            print(
                f"{table_name}: {actual} / {expected}"
            )

            if actual != expected:
                raise RuntimeError(
                    f"Record count mismatch: {table_name}"
                )

            total_records += actual

    # =====================================
    # 11. SUCCESS
    # =====================================

    print("\n===================================")
    print("MIGRATION COMPLETED SUCCESSFULLY!")
    print("Tables:", len(TABLE_NAMES))
    print("Records:", total_records)
    print("===================================")

except Exception as error:

    print("\nMIGRATION FAILED!")
    print("Error:", error)

finally:

    mysql_engine.dispose()

    if postgres_engine is not None:
        postgres_engine.dispose()
