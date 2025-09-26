# MySQL Connector setup, provides get_db and close_db functions
# /app/db.py

import mysql.connector,math
from mysql.connector import pooling
from flask import g,request  # We don't need current_app here anymore

db_pool = None

def init_app(app):
    """Initialize the database connection pool."""
    global db_pool
    try:
        # We need to be inside an app context to access config,
        # but the app object is passed directly, so we use it.
        db_pool = mysql.connector.pooling.MySQLConnectionPool(
            pool_name="gadget_mart_pool",
            pool_size=5,
            pool_reset_session=True,
            # --- THE FIX ---
            # Use 'app.config' instead of 'current_app.config'
            host=app.config['MYSQL_HOST'],
            user=app.config['MYSQL_USER'],
            password=app.config['MYSQL_PASSWORD'],
            database=app.config['MYSQL_DB']
            # --- END FIX ---
        )
        print("MySQL Connection Pool created successfully.")
    except mysql.connector.Error as err:
        print(f"Error creating connection pool: {err}")
        exit(1)

    # This part is fine, it registers a function to be called later
    app.teardown_appcontext(close_db)

def get_db():
    """
    Opens a new database connection from the pool if there is none yet for the
    current application context.
    """
    if 'db' not in g:
        if db_pool:
            g.db = db_pool.get_connection()
        else:
            raise RuntimeError("Database pool is not initialized.")
    return g.db

def close_db(e=None):
    """
    Closes the database connection by returning it to the pool.
    This is called automatically at the end of each request.
    """
    db = g.pop('db', None)
    if db is not None and db.is_connected():
        db.close()

def execute_paginated_query(base_query, params, count_query, count_params):
    """
    A centralized helper function to perform paginated queries.
    """
    db = get_db()
    cursor = db.cursor(dictionary=True)
    try:
        page = int(request.args.get('page', 1))
        limit = int(request.args.get('limit', 10))
        offset = (page - 1) * limit

        cursor.execute(count_query, count_params)
        # Add a failsafe for the count query result
        count_result = cursor.fetchone()
        total_records = count_result['total'] if count_result else 0
        
        total_pages = math.ceil(total_records / limit) if total_records > 0 else 1

        paginated_query = f"{base_query} LIMIT %s OFFSET %s"
        final_params = params + (limit, offset)
        cursor.execute(paginated_query, final_params)
        data = cursor.fetchall()

        return {
            "data": data,
            "pagination": { "current_page": page, "total_pages": total_pages, "total_records": total_records }
        }
    finally:
        if cursor: cursor.close()