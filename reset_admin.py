import sqlite3
import os
from getpass import getpass
from werkzeug.security import generate_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE = os.path.join(BASE_DIR, "canteen.db")

conn = sqlite3.connect(DATABASE)

admins = conn.execute(
    "SELECT admin_id, name, email FROM admins"
).fetchall()

if not admins:
    print("No admin account found.")
else:
    print("\nRegistered Admin Accounts:")
    for admin in admins:
        print(f"ID: {admin[0]} | Name: {admin[1]} | Email: {admin[2]}")

    email = input("\nEnter your admin email: ").strip().lower()

    admin = conn.execute(
        "SELECT admin_id FROM admins WHERE email = ?",
        (email,)
    ).fetchone()

    if admin:
        password = getpass("Enter your new password: ")
        confirm = getpass("Confirm new password: ")

        if len(password) < 8:
            print("Password must contain at least 8 characters.")
        elif password != confirm:
            print("Passwords do not match.")
        else:
            hashed = generate_password_hash(password)

            conn.execute(
                "UPDATE admins SET password = ? WHERE admin_id = ?",
                (hashed, admin[0])
            )
            conn.commit()
            print("\nAdmin password reset successfully!")
    else:
        print("Admin email not found.")

conn.close()