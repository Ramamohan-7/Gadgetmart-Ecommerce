# /manage.py

import argparse
from getpass import getpass
from app import create_app
from app.db import get_db
from passlib.hash import pbkdf2_sha256 as sha256
import mysql.connector

def create_admin(email, password):
    """
    Creates a new admin user in the database.
    This function must be run within a Flask application context.
    """
    # Hash the password using the exact same method as the application
    password_hash = sha256.hash(password)
    
    # Get the database connection from the application context
    db = get_db()
    cursor = db.cursor(dictionary=True)

    try:
        # Check if the user already exists
        cursor.execute("SELECT user_id FROM users WHERE email = %s", (email,))
        if cursor.fetchone():
            print(f"Error: An admin with the email '{email}' already exists.")
            return

        # Insert the new admin user
        cursor.execute(
            """
            INSERT INTO users (email, password_hash, full_name, role, is_active, email_verified)
            VALUES (%s, %s, %s, 'admin', TRUE, TRUE)
            """,
            (email, password_hash, 'Admin User')
        )
        
        db.commit()
        print(f"Admin user '{email}' created successfully!")

    except mysql.connector.Error as err:
        db.rollback()
        print(f"Database error: {err}")
    finally:
        cursor.close()


if __name__ == '__main__':
    # Set up command-line argument parsing
    parser = argparse.ArgumentParser(description="Manage the Gadget Mart application.")
    parser.add_argument('email', type=str, help="The email address for the new admin user.")
    args = parser.parse_args()

    # Securely prompt for the password
    password = getpass("Enter password for the new admin: ")
    confirm_password = getpass("Confirm password: ")

    if not password:
        print("Password cannot be empty. Aborting.")
        exit(1)

    if password != confirm_password:
        print("Passwords do not match. Aborting.")
        exit(1)

    # Create a Flask app instance to establish an application context
    app = create_app()

    # The 'with app.app_context()' is CRUCIAL. It makes the database
    # and other Flask extensions available to our script.
    with app.app_context():
        create_admin(args.email, password)