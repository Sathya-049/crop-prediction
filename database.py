
import os
import mysql.connector

def get_db_connection():

    # Online database settings from Render
    db_host = os.getenv("DB_HOST")
    db_user = os.getenv("DB_USER")
    db_password = os.getenv("DB_PASSWORD")
    db_name = os.getenv("DB_NAME")
    db_port = int(os.getenv("DB_PORT", "3306"))

    # Use XAMPP when online database variables are not configured
    if not db_host:
        return mysql.connector.connect(
            host="localhost",
            user="root",
            password="",
            database="farm_db"
        )

    # Connect to online MySQL
    return mysql.connector.connect(
        host=db_host,
        user=db_user,
        password=db_password,
        database=db_name,
        port=db_port
    )
