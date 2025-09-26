# In repair_passwords.py

import mysql.connector
from werkzeug.security import generate_password_hash
import getpass # To securely ask for password if needed

# --- IMPORTANT: CONFIGURE YOUR DATABASE CONNECTION HERE ---
# --- Replace with your actual database credentials ---
db_config = {
    'user': 'root',
    'password': 'ram505404',
    'host':  'localhost',
    'database': 'gadget_mart_db'
}
# ---------------------------------------------------------

def find_bad_hashes():
    """
    Finds all users whose password_hash is not in the correct Werkzeug format.
    """
    try:
        cnx = mysql.connector.connect(**db_config)
        cursor = cnx.cursor(dictionary=True)

        print("Searching for users with invalid password hashes...")

        # A valid Werkzeug hash ALWAYS starts with 'pbkdf2:sha256:'
        # This will find any password that is plain text OR an old MD5/SHA1 hash.
        cursor.execute("SELECT user_id, email, password_hash FROM users WHERE password_hash NOT LIKE 'pbkdf2:sha256:%'")
        
        users_with_bad_passwords = cursor.fetchall()

        if not users_with_bad_passwords:
            print("\nSUCCESS: All user passwords appear to be in the correct format.")
            return

        print(f"\nWARNING: Found {len(users_with_bad_passwords)} users with incorrectly formatted passwords!")
        print("You must manually reset the passwords for these users.")
        print("-----------------------------------------------------")
        
        for user in users_with_bad_passwords:
            print(f"  - User ID: {user['user_id']}, Email: {user['email']}, Current Invalid Hash: {user['password_hash']}")

        print("-----------------------------------------------------")

    except mysql.connector.Error as err:
        print(f"Database error: {err}")
    finally:
        if 'cnx' in locals() and cnx.is_connected():
            cursor.close()
            cnx.close()

if __name__ == '__main__':
    find_bad_hashes()