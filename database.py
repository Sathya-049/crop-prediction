import os
import mysql.connector
import psycopg2
from psycopg2.extras import RealDictCursor


class PostgreSQLConnection:
    def __init__(self, connection):
        self.connection = connection

    def cursor(self, dictionary=False):
        if dictionary:
            return self.connection.cursor(cursor_factory=RealDictCursor)
        return self.connection.cursor()

    def commit(self):
        self.connection.commit()

    def rollback(self):
        self.connection.rollback()

    def close(self):
        self.connection.close()

    def is_connected(self):
        return self.connection.closed == 0


def get_db_connection():
    database_url = os.getenv("DATABASE_URL")

    if database_url:
        if database_url.startswith("postgres://"):
            database_url = database_url.replace(
                "postgres://", "postgresql://", 1
            )

        connection = psycopg2.connect(
            database_url,
            connect_timeout=15
        )

        return PostgreSQLConnection(connection)

    return mysql.connector.connect(
        host="localhost",
        user="root",
        password="",
        database="farm_db"
    )