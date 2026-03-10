# Contents of /robo-advisor/scripts/seed_data.py

import json
import sqlite3


def seed_data(db_connection):
    cursor = db_connection.cursor()

    # Load initial data from JSON files
    with open("../data/universes/sp100.json") as f:
        sp100_data = json.load(f)

    # Seed the stock universe into the database
    for stock in sp100_data:
        cursor.execute(
            """
            INSERT INTO stock_universe (ticker, name)
            VALUES (?, ?)
        """,
            (stock["ticker"], stock["name"]),
        )

    # Commit the changes
    db_connection.commit()


if __name__ == "__main__":
    # Connect to the database
    conn = sqlite3.connect("../src/database/connection.db")
    seed_data(conn)
    conn.close()
