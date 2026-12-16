import openpyxl
import pymysql
import re
from pathlib import Path
from getpass import getpass

root = Path(r"D:\UPI-Transaction-Analysis-main\UPI-Transaction-Analysis-main")

excel = root / "02_Data_Validation" / "UPI_Capstone_Data_Validation.xlsx"
sqlfile = root / "03_SQL" / "UPI_Capstone_Step3_DDL.sql"

print("Reading Excel workbook...")

wb = openpyxl.load_workbook(
    excel, read_only=True, data_only=True
)

tables = {
    "customer_master": ("customer_master", 10000),
    "device_info": ("device_info", 12000),
    "merchant_info": ("merchant_info", 500),
    "upi_account_details": ("upi_accounts", 12000),
    "upi_transaction_history": ("transactions", 100000),
    "customer_feedback_surveys": ("feedback", 4000),
    "fraud_alert_history": ("fraud_alerts", 2000)
}

password = getpass("Enter MySQL password: ")

conn = pymysql.connect(
    host="localhost",
    user="root",
    password=password,
    charset="utf8mb4",
    autocommit=False
)

cursor = conn.cursor()

try:
    cursor.execute("CREATE DATABASE IF NOT EXISTS upi_capstone_db")
    cursor.execute("USE upi_capstone_db")

    print("Database connected successfully")

    sql = sqlfile.read_text(encoding="utf-8-sig")

    statements = re.findall(
        r"CREATE TABLE (\w+) \(.*?\n\);",
        sql, re.S
    )

    if set(statements) != set(tables):
        raise ValueError("Unexpected SQL table definitions")

    cursor.execute("SHOW TABLES")
    existing = {row[0] for row in cursor.fetchall()}

    for table in tables:
        if table in existing:
            cursor.execute(f"SELECT COUNT(*) FROM `{table}`")
            if cursor.fetchone()[0] > 0:
                raise ValueError(f"{table} already contains data")

    for match in re.finditer(
        r"CREATE TABLE (\w+) \(.*?\n\);", sql, re.S
    ):
        if match.group(1) not in existing:
            cursor.execute(match.group(0))

    print("Tables created successfully")

    conn.begin()

    for table, (sheet, expected) in tables.items():

        print("Importing", table)

        ws = wb[sheet]
        rows = ws.values

        headers = [
            str(h).strip().lower() for h in next(rows)
        ]

        cursor.execute(f"SHOW COLUMNS FROM `{table}`")
        columns = [row[0] for row in cursor.fetchall()]

        missing = [c for c in columns if c not in headers]

        if missing:
            raise ValueError(
                f"{sheet}: Missing columns {missing}. Headers: {headers}"
            )

        indexes = [headers.index(c) for c in columns]

        fields = ",".join(f"`{c}`" for c in columns)
        placeholders = ",".join(["%s"] * len(columns))

        query = (
            f"INSERT INTO `{table}` ({fields}) "
            f"VALUES ({placeholders})"
        )

        batch = []
        count = 0

        for row in rows:
            values = []

            for col, index in zip(columns, indexes):
                value = row[index]

                if isinstance(value, str):
                    value = value.strip()

                    if value.lower() == "true":
                        value = 1
                    elif value.lower() == "false":
                        value = 0
                    elif value == "":
                        value = None

                values.append(value)

            if all(v is None for v in values):
                continue

            batch.append(tuple(values))
            count += 1

            if len(batch) == 500:
                cursor.executemany(query, batch)
                batch.clear()

        if batch:
            cursor.executemany(query, batch)

        cursor.execute(f"SELECT COUNT(*) FROM `{table}`")

        if cursor.fetchone()[0] != expected:
            raise ValueError(f"Row count mismatch in {table}")

        print(table, ":", count, "records verified")

    conn.commit()

    print("SUCCESS: 140500 records imported")

except Exception as error:
    conn.rollback()
    print("ERROR:", error)

finally:
    wb.close()
    cursor.close()
    conn.close()
