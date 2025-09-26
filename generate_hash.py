# In generate_hash.py
from werkzeug.security import generate_password_hash

# Enter the temporary password here
plain_password = "ram12345"

# Generate the hash
hashed_password = generate_password_hash(plain_password)

print("Copy the following hash into your database:")
print(hashed_password)