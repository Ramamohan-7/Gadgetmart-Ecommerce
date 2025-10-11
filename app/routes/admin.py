# /app/routes/admin.py
from flask import (
    Blueprint, render_template, request, redirect, url_for, flash,
    session, jsonify, current_app
)
from app.db import get_db
import mysql.connector
import pandas as pd
import json,math
from datetime import datetime

admin_bp = Blueprint('admin', __name__, url_prefix='/admin')

# ---------------- safe before_request (avoid decorator wrapping recursion) ----------------
@admin_bp.before_request
def before_request():
    """
    Protects all routes in this blueprint by checking the endpoint.
    This is a robust method that won't interfere with other blueprints.
    """
    # This check ensures the rule only applies to endpoints within this blueprint
    if request.endpoint and request.endpoint.startswith(admin_bp.name + '.'):
        if 'user_id' not in session:
            flash('Please log in to access this area.', 'warning')
            return redirect(url_for('auth.login', next=request.path))
        if session.get('role') != 'admin':
            flash('You do not have permission to access the requested page.', 'danger')
            return redirect(url_for('auth.profile')) # Redirect to a safe page

# ---------------- helper: compute date filters ----------------
def date_filter_sql(filter_key):
    """
    Returns SQL condition and grouping for filters: day, week, month, year
    We'll return tuple (where_clause, group_by_expr)
    """
    if filter_key == 'day':
        # today: group by hour
        where = "DATE(created_at) = CURDATE()"
        group = "HOUR(created_at)"
    elif filter_key == 'week':
        where = "YEARWEEK(created_at) = YEARWEEK(NOW())"
        group = "DATE(created_at)"
    elif filter_key == 'year':
        where = "YEAR(created_at) = YEAR(NOW())"
        group = "MONTH(created_at)"
    else:  # default month
        where = "MONTH(created_at) = MONTH(NOW()) AND YEAR(created_at)=YEAR(NOW())"
        group = "DATE(created_at)"
    return where, group

# ---------------- DASHBOARD ----------------
@admin_bp.route('/dashboard')
def dashboard():
    db = get_db()
    cursor = db.cursor(dictionary=True)

    # default filter is month
    filter_key = request.args.get('filter', 'month')

    # Earnings - based on new business rules and in-table refunds
    try:
        cursor.execute("""
            SELECT
                COALESCE(SUM(
                    CASE
                        -- Exclude orders that have a 'processed' refund status from earnings
                        WHEN refund_status = 'processed' THEN 0
                        -- Rule 1: For online payments (not COD), count if not pending or cancelled
                        WHEN payment_method != 'cod' AND status NOT IN ('pending', 'cancelled') THEN total_amount
                        -- Rule 2: For COD, count only if delivered
                        WHEN payment_method = 'cash on delivery' AND status = 'delivered' THEN total_amount
                        ELSE 0
                    END
                ), 0) AS total_earnings
            FROM orders;
        """)
        row = cursor.fetchone() or {'total_earnings': 0}
        if row and 'total_earnings' in row and row['total_earnings'] is not None:
            total_earnings = float(row['total_earnings'])
        else:
            total_earnings = 0
    except Exception as e:
        current_app.logger.error(f"Error fetching total earnings: {e}", exc_info=True)
        total_earnings = 0

    print("###################",total_earnings)
    # Users counts (exclude admins)
    cursor.execute("SELECT COUNT(*) AS cnt FROM users WHERE role != 'admin'")
    total_users = cursor.fetchone()['cnt'] or 0
    cursor.execute("SELECT COUNT(*) AS cnt FROM users WHERE role = 'buyer'")
    buyers = cursor.fetchone()['cnt'] or 0
    cursor.execute("SELECT COUNT(*) AS cnt FROM users WHERE role = 'seller'")
    sellers = cursor.fetchone()['cnt'] or 0

    # Approval requests
    cursor.execute("SELECT COUNT(*) AS cnt FROM sellers WHERE verification_status = 'pending'")
    seller_requests = cursor.fetchone()['cnt'] or 0
    cursor.execute("SELECT COUNT(*) AS cnt FROM products WHERE approval_status = 'pending'")
    product_requests = cursor.fetchone()['cnt'] or 0
    total_requests = (seller_requests or 0) + (product_requests or 0)

    # Products
    cursor.execute("SELECT COUNT(*) AS cnt FROM products")
    total_products = cursor.fetchone()['cnt'] or 0
    cursor.execute("SELECT COUNT(*) AS cnt FROM products WHERE approval_status = 'approved'")
    active_products = cursor.fetchone()['cnt'] or 0
    cursor.execute("SELECT COUNT(*) AS cnt FROM products WHERE approval_status != 'approved'")
    inactive_products = cursor.fetchone()['cnt'] or 0

    # Orders
    cursor.execute("SELECT COUNT(*) AS cnt FROM orders")
    total_orders = cursor.fetchone()['cnt'] or 0
    cursor.execute("SELECT COUNT(*) AS cnt FROM orders WHERE status = 'processed'")
    processed_orders = cursor.fetchone()['cnt'] or 0
    cursor.execute("SELECT COUNT(*) AS cnt FROM orders WHERE status = 'pending'")
    pending_orders = cursor.fetchone()['cnt'] or 0

    cursor.close()

    stats = {
        "total_earnings": total_earnings,
        "total_users": total_users,
        "buyers": buyers,
        "sellers": sellers,
        "total_requests": total_requests,
        "seller_requests": seller_requests,
        "product_requests": product_requests,
        "total_products": total_products,
        "active_products": active_products,
        "inactive_products": inactive_products,
        "total_orders": total_orders,
        "processed_orders": processed_orders,
        "pending_orders": pending_orders
    }

    return render_template('admin/dashboard.html', stats=stats)

# ---------------- API: stats endpoint (used by JS to fetch when filter changes) ----------------
@admin_bp.route('/api/stats')
def api_stats():
    """
    Returns JSON of all counts / earnings appropriate to a requested filter.
    filter param: day | week | month | year
    The filter will be applied where it makes sense (earnings/orders), while totals that are not time-bound
    will still reflect overall counts (you can enhance to be time-limited if desired).
    """
    filter_key = request.args.get('filter', 'month')
    where_clause, group_by = date_filter_sql(filter_key)

    db = get_db()
    cursor = db.cursor(dictionary=True)

    # Earnings for the filter range
    try:
        q = f"SELECT COALESCE(SUM(total_amount),0) AS filtered_earnings FROM orders WHERE {where_clause} AND status='processed'"
        cursor.execute(q)
        filtered_earnings = cursor.fetchone()['filtered_earnings'] or 0
    except Exception:
        filtered_earnings = 0

    # Orders count in range
    try:
        q = f"SELECT COUNT(*) AS cnt FROM orders WHERE {where_clause}"
        cursor.execute(q)
        filtered_orders = cursor.fetchone()['cnt'] or 0
    except Exception:
        filtered_orders = 0

    # Processed / pending within range
    try:
        q = f"SELECT SUM(CASE WHEN status='processed' THEN 1 ELSE 0 END) AS processed, SUM(CASE WHEN status='pending' THEN 1 ELSE 0 END) AS pending FROM orders WHERE {where_clause}"
        cursor.execute(q)
        rr = cursor.fetchone()
        processed = rr.get('processed', 0) or 0
        pending = rr.get('pending', 0) or 0
    except Exception:
        processed = 0
        pending = 0

    # Other items: user & product counts remain full totals (not filtered). If you want time-bound new-users, change later.
    cursor.execute("SELECT COUNT(*) AS cnt FROM users WHERE role != 'admin'")
    total_users = cursor.fetchone()['cnt'] or 0
    cursor.execute("SELECT COUNT(*) AS cnt FROM users WHERE role='buyer'")
    buyers = cursor.fetchone()['cnt'] or 0
    cursor.execute("SELECT COUNT(*) AS cnt FROM users WHERE role='seller'")
    sellers = cursor.fetchone()['cnt'] or 0

    cursor.execute("SELECT COUNT(*) AS cnt FROM sellers WHERE verification_status='pending'")
    seller_requests = cursor.fetchone()['cnt'] or 0
    cursor.execute("SELECT COUNT(*) AS cnt FROM products WHERE approval_status='pending'")
    product_requests = cursor.fetchone()['cnt'] or 0

    cursor.execute("SELECT COUNT(*) AS cnt FROM products")
    total_products = cursor.fetchone()['cnt'] or 0
    cursor.execute("SELECT COUNT(*) AS cnt FROM products WHERE approval_status='approved'")
    active_products = cursor.fetchone()['cnt'] or 0
    cursor.execute("SELECT COUNT(*) AS cnt FROM products WHERE approval_status!='approved'")
    inactive_products = cursor.fetchone()['cnt'] or 0

    cursor.close()

    payload = {
        "filter": filter_key,
        "earnings": filtered_earnings,
        "orders": filtered_orders,
        "orders_processed": processed,
        "orders_pending": pending,
        "total_users": total_users,
        "buyers": buyers,
        "sellers": sellers,
        "seller_requests": seller_requests,
        "product_requests": product_requests,
        "total_products": total_products,
        "active_products": active_products,
        "inactive_products": inactive_products
    }
    return jsonify(payload)

# ---------------- USER MANAGEMENT (FINAL PREMIUM API V3) ----------------

import math # Add this import at the top of your file if it's not there

# Helper function for time-based filtering
def get_time_filter_sql(period, date_column='created_at'):
    """Returns a SQL WHERE clause for a given time period."""
    if period == 'today': return f"DATE({date_column}) = CURDATE()"
    elif period == 'week': return f"YEARWEEK({date_column}, 1) = YEARWEEK(NOW(), 1)"
    elif period == 'year': return f"YEAR({date_column}) = YEAR(NOW())"
    return f"YEAR({date_column}) = YEAR(NOW()) AND MONTH({date_column}) = MONTH(NOW())"

# Route to render the HTML shell
@admin_bp.route('/users')
def user_management():
    return render_template('admin/user_management.html')

# Helper function to execute pagination queries and return a structured response
def execute_paginated_query(base_query, params, count_query, count_params):
    db = get_db()
    cursor = db.cursor(dictionary=True)
    try:
        page = int(request.args.get('page', 1))
        limit = int(request.args.get('limit', 10))
        offset = (page - 1) * limit

        cursor.execute(count_query, count_params)
        total_records = cursor.fetchone()['total']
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
        cursor.close()

# API to get STATS ONLY. Tables are fetched separately for better performance.
@admin_bp.route('/api/user_management_stats', methods=['GET'])
def get_user_management_stats():
    period = request.args.get('period', 'month')
    db = get_db()
    cursor = db.cursor(dictionary=True)
    try:
        time_filter_users = get_time_filter_sql(period, 'u.created_at')
        stats_query = f"SELECT SUM(IF(u.role = 'seller', 1, 0)) AS totalSellers, SUM(IF(u.role = 'seller' AND u.is_active = 1, 1, 0)) AS activeSellers, SUM(IF(u.role = 'buyer', 1, 0)) AS totalBuyers, SUM(IF(u.role = 'buyer' AND u.is_active = 1, 1, 0)) AS activeBuyers FROM users u LEFT JOIN sellers s ON u.user_id = s.seller_id WHERE {time_filter_users} AND u.role != 'admin' AND (u.role = 'buyer' OR s.verification_status = 'approved');"
        cursor.execute(stats_query)
        user_stats = cursor.fetchone()

        approvals_query = f"SELECT SUM(IF(s.verification_status = 'pending', 1, 0)) AS approvalRequests, SUM(IF(s.verification_status = 'rejected', 1, 0)) AS rejectedApprovals FROM sellers s WHERE {get_time_filter_sql(period, 's.created_at')};"
        cursor.execute(approvals_query)
        approval_stats = cursor.fetchone()
        
        reactivation_query = f"SELECT SUM(IF(u.reactivation_request = 1, 1, 0)) as totalRequests, SUM(IF(u.reactivation_request = 1 AND u.role = 'seller', 1, 0)) as sellerRequests, SUM(IF(u.reactivation_request = 1 AND u.role = 'buyer', 1, 0)) as buyerRequests FROM users u WHERE {time_filter_users} AND u.is_active = 0;"
        cursor.execute(reactivation_query)
        reactivation_stats = cursor.fetchone()

        stats = {
            "totalSellers": user_stats.get('totalSellers', 0) or 0, "activeSellers": user_stats.get('activeSellers', 0) or 0,
            "totalBuyers": user_stats.get('totalBuyers', 0) or 0, "activeBuyers": user_stats.get('activeBuyers', 0) or 0,
            "approvalRequests": approval_stats.get('approvalRequests', 0) or 0, "rejectedApprovals": approval_stats.get('rejectedApprovals', 0) or 0,
            "activationRequests": reactivation_stats.get('totalRequests', 0) or 0, "sellerActivation": reactivation_stats.get('sellerRequests', 0) or 0,
            "buyerActivation": reactivation_stats.get('buyerRequests', 0) or 0,
        }
        print("###################",stats)
        return jsonify({"stats": stats})
    except Exception as e:
        current_app.logger.error(f"Error fetching user stats: {e}")
        return jsonify({"error": "Failed to retrieve stats"}), 500
    finally:
        cursor.close()

# APIs for each table, now with pagination
@admin_bp.route('/api/users_table', methods=['GET'])
def filter_users_table_data():
    """API for the main users table with filtering and pagination."""
    try:
        period = request.args.get('period', 'month')
        filter_by = request.args.get('filter', 'all')
        time_filter = get_time_filter_sql(period, 'u.created_at')
        
        specific_filter = ""
        if filter_by == 'seller': specific_filter = "AND u.role = 'seller'"
        elif filter_by == 'buyer': specific_filter = "AND u.role = 'buyer'"
        elif filter_by == 'active': specific_filter = "AND u.is_active = 1"
        elif filter_by == 'inactive': specific_filter = "AND u.is_active = 0"

        base_query = f"""
            FROM users u LEFT JOIN sellers s ON u.user_id = s.seller_id
            WHERE {time_filter} AND u.role != 'admin' AND (u.role = 'buyer' OR s.verification_status = 'approved') {specific_filter}
        """
        # CRITICAL FIX: Added u.profile_image to the SELECT statement
        data_query = f"SELECT u.user_id as id, u.full_name as name, u.email, u.role, u.is_active, u.deactivation_reason, u.profile_image, DATE_FORMAT(u.created_at, '%Y-%m-%d') as joined {base_query} ORDER BY u.created_at DESC"
        count_query = f"SELECT count(*) as total {base_query}"
        
        return jsonify(execute_paginated_query(data_query, (), count_query, ()))
    except Exception as e:
        current_app.logger.error(f"Error filtering users table: {e}", exc_info=True)
        return jsonify({"error": "An internal error occurred."}), 500

@admin_bp.route('/api/approvals_table', methods=['GET'])
def filter_approvals_table_data():
    """API for the seller approvals table."""
    try:
        period = request.args.get('period', 'month')
        filter_by = request.args.get('filter', 'pending')
        time_filter = get_time_filter_sql(period, 's.created_at')
        params = [filter_by]
        base_query = f"FROM sellers s JOIN users u ON s.seller_id = u.user_id WHERE {time_filter} AND s.verification_status = %s"
        # CRITICAL FIX: Added u.profile_image to the SELECT statement
        data_query = f"SELECT s.seller_id as id, u.full_name as name, u.email, u.profile_image, DATE_FORMAT(s.created_at, '%Y-%m-%d') as requestDate, s.verification_status as status, s.rejection_reason as reason {base_query} ORDER BY s.created_at DESC"
        count_query = f"SELECT count(*) as total {base_query}"
        return jsonify(execute_paginated_query(data_query, tuple(params), count_query, tuple(params)))
    except Exception as e:
        current_app.logger.error(f"Error filtering approvals table: {e}", exc_info=True)
        return jsonify({"error": "An internal error occurred."}), 500

@admin_bp.route('/api/reactivations_table', methods=['GET'])
def filter_reactivations_table_data():
    """API for the reactivation requests table."""
    try:
        period = request.args.get('period', 'month')
        filter_by = request.args.get('filter', 'all')
        time_filter = get_time_filter_sql(period, 'u.updated_at')
        specific_filter = ""
        if filter_by == 'seller': specific_filter = "AND u.role = 'seller'"
        elif filter_by == 'buyer': specific_filter = "AND u.role = 'buyer'"
        base_query = f"FROM users u WHERE {time_filter} AND u.is_active = 0 AND u.reactivation_request = 1 {specific_filter}"
        # CRITICAL FIX: Added u.profile_image to the SELECT statement
        data_query = f"SELECT u.user_id as id, u.full_name as name, u.email, u.role, u.profile_image, DATE_FORMAT(u.updated_at, '%Y-%m-%d') as requestDate, u.deactivation_reason as reason {base_query} ORDER BY u.updated_at DESC"
        count_query = f"SELECT count(*) as total {base_query}"
        return jsonify(execute_paginated_query(data_query, (), count_query, ()))
    except Exception as e:
        current_app.logger.error(f"Error filtering reactivations table: {e}", exc_info=True)
        return jsonify({"error": "An internal error occurred."}), 500

# Action APIs (unchanged, but provided for completeness)
@admin_bp.route('/api/update_user_status', methods=['POST'])
def update_user_status():
    """Updates a user's status and deactivation reason."""
    data = request.get_json()
    user_id = data.get('userId')
    status = data.get('status')
    reason = data.get('reason')

    is_active_flag = 1 if status == 'active' else 0
    # The reason should be set only when deactivating.
    reason_to_set = reason if status == 'inactive' else None
    reactivation_flag = 0

    db = get_db()
    cursor = db.cursor()

    try:
        # **FIX:** Changed `reason` to `deactivation_reason`
        cursor.execute(
            "UPDATE users SET is_active = %s, deactivation_reason = %s, reactivation_request = %s WHERE user_id = %s",
            (is_active_flag, reason_to_set, reactivation_flag, user_id)
        )
        db.commit()
        return jsonify({"success": True, "message": "User status updated."})
    except Exception as e:
        db.rollback()
        current_app.logger.error(f"Error in update_user_status: {e}", exc_info=True)
        return jsonify({"error": "Database error"}), 500
    finally:
        cursor.close()

@admin_bp.route('/api/process_approval', methods=['POST'])
def process_approval():
    data = request.get_json(); approval_id = data.get('approvalId'); action = data.get('action'); reason = data.get('reason')
    db = get_db(); cursor = db.cursor()
    try:
        if action == 'approved':
            cursor.execute("UPDATE sellers SET verification_status = 'approved', rejection_reason = NULL, reviewed_by = %s, reviewed_at = NOW() WHERE seller_id = %s", (session['user_id'], approval_id))
            cursor.execute("UPDATE users SET is_active = 1 WHERE user_id = %s", (approval_id,))
        elif action == 'rejected':
            cursor.execute("UPDATE sellers SET verification_status = 'rejected', rejection_reason = %s, reviewed_by = %s, reviewed_at = NOW() WHERE seller_id = %s", (reason, session['user_id'], approval_id))
        db.commit(); return jsonify({"success": True})
    except Exception as e: db.rollback(); return jsonify({"error": "Database error"}), 500
    finally: cursor.close()

@admin_bp.route('/api/delete_user', methods=['POST'])
def delete_user():
    data = request.get_json(); user_id = data.get('userId')
    db = get_db(); cursor = db.cursor()
    try:
        cursor.execute("DELETE FROM sellers WHERE seller_id = %s", (user_id,)); cursor.execute("DELETE FROM users WHERE user_id = %s", (user_id,))
        db.commit(); return jsonify({"success": True})
    except Exception as e: db.rollback(); return jsonify({"error": "Database error"}), 500
    finally: cursor.close()

# ---------------- END OF USER MANAGEMENT API ----------------

# ---------------- CATEGORY MANAGEMENT (FIXED & ROBUST API V2) ----------------

# Route to render the main category management page shell
@admin_bp.route('/categories')
def category_management():
    """Renders the main category management page shell."""
    return render_template('admin/categories.html')

# API to get all stat card data for the page
@admin_bp.route('/api/category_stats', methods=['GET'])
def get_category_stats():
    try:
        db = get_db()
        cursor = db.cursor(dictionary=True)
        cursor.execute("SELECT COUNT(*) as total FROM categories")
        total_categories = cursor.fetchone()['total']
        cursor.execute("SELECT COUNT(*) as total FROM subcategories")
        total_subcategories = cursor.fetchone()['total']
        stats = {
            "totalCategories": total_categories or 0,
            "totalSubcategories": total_subcategories or 0,
        }
        return jsonify({"stats": stats})
    except Exception as e:
        current_app.logger.error(f"Error fetching category stats: {e}", exc_info=True)
        return jsonify({"error": "Failed to retrieve stats"}), 500
    finally:
        if 'cursor' in locals() and cursor: cursor.close()


# API for the Category Overview table with pagination (THIS IS THE CORRECTED ROUTE)
@admin_bp.route('/api/category_overview_table', methods=['GET'])
def filter_category_overview_table():
    try:
        # THE FIX IS IN THIS SQL QUERY'S JOIN LOGIC
        base_query = """
            FROM categories c
            LEFT JOIN subcategories sc ON c.category_id = sc.category_id
            LEFT JOIN products p ON sc.subcategory_id = p.subcategory_id
            GROUP BY c.category_id, c.name, c.description
        """
        data_query = f"SELECT c.category_id, c.name, c.description, COUNT(DISTINCT sc.subcategory_id) as subcategory_count, COUNT(DISTINCT p.product_id) as product_count {base_query} ORDER BY c.name ASC"
        
        # The count query also needs to be corrected to handle the GROUP BY
        count_query = f"SELECT COUNT(*) as total FROM (SELECT c.category_id {base_query}) as subquery"

        return jsonify(execute_paginated_query(data_query, (), count_query, ()))
    except Exception as e:
        current_app.logger.error(f"FATAL ERROR in /api/category_overview_table: {e}", exc_info=True)
        return jsonify({"error": "An internal error occurred. Check server logs."}), 500


# API for the Category Details table with pagination
@admin_bp.route('/api/category_details_table', methods=['GET'])
def filter_category_details_table():
    try:
        base_query = """
            FROM categories c
            LEFT JOIN subcategories sc ON c.category_id = sc.category_id
            GROUP BY c.category_id, c.name
        """
        data_query = f"SELECT c.category_id, c.name, GROUP_CONCAT(sc.name SEPARATOR ', ') as subcategories {base_query} ORDER BY c.name ASC"
        count_query = f"SELECT COUNT(*) as total FROM categories"
        return jsonify(execute_paginated_query(data_query, (), count_query, ()))
    except Exception as e:
        current_app.logger.error(f"FATAL ERROR in /api/category_details_table: {e}", exc_info=True)
        return jsonify({"error": "An internal error occurred. Check server logs."}), 500


# API to get a simple list of all categories for form dropdowns
@admin_bp.route('/api/all_categories', methods=['GET'])
def get_all_categories():
    try:
        db = get_db()
        cursor = db.cursor(dictionary=True)
        cursor.execute("SELECT category_id, name FROM categories ORDER BY name ASC")
        categories = cursor.fetchall()
        return jsonify(categories)
    except Exception as e:
        current_app.logger.error(f"Error fetching all categories: {e}", exc_info=True)
        return jsonify({"error": "Could not load categories"}), 500
    finally:
        if 'cursor' in locals() and cursor: cursor.close()


# API to add a new category
@admin_bp.route('/api/add_category', methods=['POST'])
def add_category():
    try:
        data = request.get_json()
        name = data.get('name')
        description = data.get('description', '')
        if not name: return jsonify({"error": "Category name is required."}), 400
        db = get_db()
        cursor = db.cursor()
        cursor.execute("INSERT INTO categories (name, description) VALUES (%s, %s)", (name, description))
        db.commit()
        return jsonify({"success": True, "message": f"Category '{name}' added successfully."})
    except mysql.connector.Error as err:
        db.rollback()
        if err.errno == 1062: return jsonify({"error": f"Category '{name}' already exists."}), 409
        current_app.logger.error(f"Error adding category: {err}", exc_info=True)
        return jsonify({"error": "A database error occurred."}), 500
    finally:
        if 'cursor' in locals() and cursor: cursor.close()


# API to add multiple new subcategories
@admin_bp.route('/api/add_subcategories', methods=['POST'])
def add_subcategories():
    try:
        data = request.get_json()
        category_id = data.get('categoryId')
        subcategory_names = data.get('subcategories', [])
        if not category_id or not subcategory_names:
            return jsonify({"error": "Category and at least one subcategory name are required."}), 400
        
        db = get_db()
        cursor = db.cursor()
        insert_query = "INSERT INTO subcategories (name, category_id) VALUES (%s, %s)"
        data_to_insert = [(name.strip(), category_id) for name in subcategory_names if name.strip()]
        
        if not data_to_insert: return jsonify({"error": "No valid subcategory names provided."}), 400
            
        cursor.executemany(insert_query, data_to_insert)
        db.commit()
        return jsonify({"success": True, "message": f"{len(data_to_insert)} subcategories added successfully."})
    except mysql.connector.Error as err:
        db.rollback()
        if err.errno == 1062: return jsonify({"error": "One or more subcategories already exist in this category."}), 409
        current_app.logger.error(f"Error adding subcategories: {err}", exc_info=True)
        return jsonify({"error": "A database error occurred."}), 500
    finally:
        if 'cursor' in locals() and cursor: cursor.close()

# ---------------- END OF CATEGORY MANAGEMENT API ----------------
# Route to render the HTML shell
@admin_bp.route('/products')
def product_management():
    """Renders the main Admin Product Management page shell."""
    return render_template('admin/product_management.html')

# Helper function to execute pagination queries
def execute_paginated_query(base_query, params, count_query, count_params):
    db = get_db()
    cursor = db.cursor(dictionary=True)
    try:
        page = int(request.args.get('page', 1))
        limit = int(request.args.get('limit', 10))
        offset = (page - 1) * limit
        cursor.execute(count_query, count_params)
        total_records = cursor.fetchone()['total']
        total_pages = math.ceil(total_records / limit) if total_records > 0 else 1
        paginated_query = f"{base_query} LIMIT %s OFFSET %s"
        final_params = params + (limit, offset)
        cursor.execute(paginated_query, final_params)
        data = cursor.fetchall()
        return { "data": data, "pagination": { "current_page": page, "total_pages": total_pages, "total_records": total_records } }
    finally:
        cursor.close()

# API for stats (remains the same)
@admin_bp.route('/api/product_management_stats', methods=['GET'])
def get_product_management_stats():
    # ... (This function from the previous answer is correct)
    period = request.args.get('period', 'month')
    db = get_db()
    cursor = db.cursor(dictionary=True)
    try:
        time_filter = get_time_filter_sql(period, 'p.created_at')
        stats_query = f"SELECT COUNT(p.product_id) AS totalProducts, COUNT(DISTINCT p.subcategory_id) AS totalSubcategories FROM products p WHERE {time_filter};"
        cursor.execute(stats_query)
        product_stats = cursor.fetchone()
        approvals_query = f"SELECT SUM(IF(p.approval_status = 'pending', 1, 0)) AS approvalRequests, SUM(IF(p.approval_status = 'approved', 1, 0)) AS approvedRequests, SUM(IF(p.approval_status = 'rejected', 1, 0)) AS rejectedRequests FROM products p WHERE {time_filter};"
        cursor.execute(approvals_query)
        approval_stats = cursor.fetchone()
        reactivation_query = f"SELECT COUNT(*) as totalRequests FROM products p WHERE {time_filter} AND p.is_active = 0 AND p.reactivation_request = 1;"
        cursor.execute(reactivation_query)
        reactivation_stats = cursor.fetchone()
        stats = {
            "totalProducts": product_stats.get('totalProducts', 0) or 0, "totalSubcategories": product_stats.get('totalSubcategories', 0) or 0,
            "approvalRequests": approval_stats.get('approvalRequests', 0) or 0, "approvedRequests": approval_stats.get('approvedRequests', 0) or 0,
            "rejectedRequests": approval_stats.get('rejectedRequests', 0) or 0, "reactivationRequests": reactivation_stats.get('totalRequests', 0) or 0,
        }
        return jsonify({"stats": stats})
    except Exception as e:
        current_app.logger.error(f"Error fetching product stats: {e}", exc_info=True)
        return jsonify({"error": "Failed to retrieve stats"}), 500
    finally:
        cursor.close()


# THIS IS THE PRIMARY FIX: API for the main products table with robust error handling
@admin_bp.route('/api/products_table', methods=['GET'])
def filter_products_table_data():
    try:
        period = request.args.get('period', 'month')
        filter_by = request.args.get('filter', 'all')
        time_filter = get_time_filter_sql(period, 'p.created_at')
        
        specific_filter = ""
        params = []
        
        if filter_by == 'active':
            specific_filter = "AND p.is_active = 1"
        elif filter_by == 'inactive':
            specific_filter = "AND p.is_active = 0"

        base_query_from = f"""
            FROM products p
            JOIN users u ON p.seller_id = u.user_id
            LEFT JOIN (SELECT product_id, image_url FROM product_images WHERE is_primary = TRUE) pi ON p.product_id = pi.product_id
            WHERE {time_filter} AND p.approval_status = 'approved' {specific_filter}
        """
        
        # FIX: Added pi.image_url to the SELECT statement
        data_query = f"SELECT p.product_id as id, p.name, CAST(p.price AS DOUBLE) AS price, p.stock_quantity AS stock, p.is_active, p.deactivation_reason, u.full_name as seller_name, pi.image_url {base_query_from} ORDER BY p.created_at DESC"
        count_query = f"SELECT count(*) as total {base_query_from}"
        
        result = execute_paginated_query(data_query, tuple(params), count_query, tuple(params))
        for row in result["data"]:
            row["price"] = float(row["price"]) if row["price"] is not None else None
            
        return jsonify(result)
    except Exception as e:
        current_app.logger.error(f"FATAL ERROR in /api/products_table: {e}", exc_info=True)
        return jsonify({"error": "An internal error occurred. Check server logs for details."}), 500

# Other table routes with added try/except blocks for safety
@admin_bp.route('/api/product_approvals_table', methods=['GET'])
def filter_product_approvals_table_data():
    """API for the seller approvals table."""
    try:
        period = request.args.get('period', 'month'); filter_by = request.args.get('filter', 'pending')
        time_filter = get_time_filter_sql(period, 'p.created_at'); params = [filter_by]
        
        # **FIX:** Added LEFT JOIN and SELECT for product image
        base_query = f"FROM products p JOIN users u ON p.seller_id = u.user_id LEFT JOIN (SELECT product_id, image_url FROM product_images WHERE is_primary = TRUE) pi ON p.product_id = pi.product_id WHERE {time_filter} AND p.approval_status = %s"
        data_query = f"SELECT p.product_id as id, p.name, u.full_name as seller_name, p.rejection_reason, DATE_FORMAT(p.created_at, '%Y-%m-%d') as requestDate, pi.image_url {base_query} ORDER BY p.created_at DESC"
        
        count_query = f"SELECT count(*) as total {base_query}"
        return jsonify(execute_paginated_query(data_query, tuple(params), count_query, tuple(params)))
    except Exception as e:
        current_app.logger.error(f"FATAL ERROR in /api/product_approvals_table: {e}", exc_info=True)
        return jsonify({"error": "An internal error occurred. Check server logs."}), 500

@admin_bp.route('/api/product_reactivations_table', methods=['GET'])
def filter_product_reactivations_table_data():
    """API for the reactivation requests table."""
    try:
        period = request.args.get('period', 'month')
        time_filter = get_time_filter_sql(period, 'p.updated_at')
        
        # **FIX:** Added LEFT JOIN and SELECT for product image
        base_query = f"FROM products p JOIN users u ON p.seller_id = u.user_id LEFT JOIN (SELECT product_id, image_url FROM product_images WHERE is_primary = TRUE) pi ON p.product_id = pi.product_id WHERE {time_filter} AND p.is_active = 0 AND p.reactivation_request = 1"
        data_query = f"SELECT p.product_id as id, p.name, u.full_name as seller_name, DATE_FORMAT(p.updated_at, '%Y-%m-%d') as requestDate, pi.image_url {base_query} ORDER BY p.updated_at DESC"
        
        count_query = f"SELECT count(*) as total {base_query}"
        return jsonify(execute_paginated_query(data_query, (), count_query, ()))
    except Exception as e:
        current_app.logger.error(f"FATAL ERROR in /api/product_reactivations_table: {e}", exc_info=True)
        return jsonify({"error": "An internal error occurred. Check server logs."}), 500
    
@admin_bp.route('/api/product/<int:product_id>')
def get_product_details(product_id):
    db = get_db()
    cursor = db.cursor(dictionary=True)
    try:
        # Fetch the product's main details
        cursor.execute("""
            SELECT 
                p.name, p.description, p.price, p.stock_quantity, p.is_active,
                p.deactivation_reason, p.rejection_reason, p.approval_status,
                u.full_name AS seller_name, u.email AS seller_email,
                sc.name AS subcategory_name, c.name AS category_name
            FROM products p
            JOIN users u ON p.seller_id = u.user_id
            LEFT JOIN subcategories sc ON p.subcategory_id = sc.subcategory_id
            LEFT JOIN categories c ON sc.category_id = c.category_id
            WHERE p.product_id = %s
        """, (product_id,))
        product = cursor.fetchone()

        if not product:
            return jsonify({"error": "Product not found."}), 404

        # Fetch all images for the product
        cursor.execute("SELECT image_url, is_primary FROM product_images WHERE product_id = %s ORDER BY is_primary DESC", (product_id,))
        images = cursor.fetchall()

        # Format the price
        if product['price'] is not None:
            product['price'] = float(product['price'])
        
        # Combine into a single JSON response
        product_details = {
            **product,
            'images': images
        }

        return jsonify(product_details)
    except Exception as e:
        current_app.logger.error(f"Error fetching product details for ID {product_id}: {e}", exc_info=True)
        return jsonify({"error": "An internal error occurred."}), 500
    finally:
        cursor.close()

# All action routes should also have try/except blocks
@admin_bp.route('/api/update_product_status', methods=['POST'])
def update_product_status():
    try:
        data = request.get_json(); product_id = data.get('productId'); status = data.get('status'); reason = data.get('reason')
        is_active_flag = 1 if status == 'active' else 0
        reason_to_set = None if is_active_flag == 1 else reason
        reactivation_flag = 0
        db = get_db(); cursor = db.cursor()
        cursor.execute("UPDATE products SET is_active = %s, deactivation_reason = %s, reactivation_request = %s WHERE product_id = %s", (is_active_flag, reason_to_set, reactivation_flag, product_id))
        db.commit(); return jsonify({"success": True})
    except Exception as e:
        db.rollback()
        current_app.logger.error(f"Error in update_product_status: {e}", exc_info=True)
        return jsonify({"error": "Database error"}), 500
    finally:
        if 'cursor' in locals() and cursor: cursor.close()


# ADD THIS NEW, UNIFIED ROUTE
@admin_bp.route('/api/process_product_approval', methods=['POST'])
def process_product_approval():
    """
    Handles both approving and rejecting a product from the admin panel.
    """
    db = get_db()
    cursor = db.cursor()
    try:
        data = request.get_json()
        product_id = data.get('productId')
        action = data.get('action') # Will be 'approved' or 'rejected'

        if not product_id or not action:
            return jsonify({'error': 'Product ID and action are required.'}), 400

        if action == 'approved':
            # Approves a product and, critically, sets its is_active flag to True
            cursor.execute(
                """UPDATE products SET 
                   approval_status='approved', 
                   is_active = TRUE, 
                   reviewed_by=%s, 
                   reviewed_at=NOW() 
                   WHERE product_id=%s""",
                (session['user_id'], product_id)
            )
            message = 'Product approved and is now active.'
        
        elif action == 'rejected':
            # Rejects a product and ensures its is_active flag is set to False
            reason = data.get('reason', 'Violation of terms.')
            cursor.execute(
                """UPDATE products SET 
                   approval_status='rejected', 
                   is_active = FALSE, 
                   rejection_reason=%s, 
                   reviewed_by=%s, 
                   reviewed_at=NOW() 
                   WHERE product_id=%s""",
                (reason, session['user_id'], product_id)
            )
            message = 'Product rejected.'
        
        else:
            return jsonify({'error': 'Invalid action specified.'}), 400
            
        db.commit()
        # TODO: Send a notification to the seller here.
        
        return jsonify({'success': True, 'message': message})
    except Exception as e:
        db.rollback()
        current_app.logger.error(f"Error processing product approval: {e}", exc_info=True)
        return jsonify({'success': False, 'message': 'An internal server error occurred.'}), 500
    finally:
        if cursor: cursor.close()

@admin_bp.route('/api/admin/products_table')

def get_admin_products_table():
    """API to fetch all products for the admin, with filtering."""
    try:
        # This API can be expanded with more filters if needed
        filter_by = request.args.get('filter', 'all')
        
        specific_filter, params = "", []
        if filter_by in ['pending', 'approved', 'rejected']:
            specific_filter = "WHERE p.approval_status = %s"
            params.append(filter_by)
        elif filter_by in ['active', 'inactive']:
             specific_filter = "WHERE p.is_active = %s"
             params.append(1 if filter_by == 'active' else 0)

        base_query = f"FROM products p JOIN users u ON p.seller_id = u.user_id {specific_filter}"
        
        data_query = f"SELECT p.product_id, p.name, p.price, p.stock_quantity, p.is_active, p.approval_status, u.full_name as seller_name {base_query} ORDER BY p.created_at DESC"
        count_query = f"SELECT COUNT(*) as total {base_query}"
        
        return jsonify(execute_paginated_query(data_query, tuple(params), count_query, tuple(params)))
    except Exception as e:
        current_app.logger.error(f"Error fetching admin products table: {e}", exc_info=True)
        return jsonify({"error": "An internal server error occurred."}), 500

@admin_bp.route('/api/admin/process_product_approval', methods=['POST'])
 # A decorator to ensure only admins can call this
def admin_process_product_approval():
    """
    Handles both approving and rejecting a product from the admin panel.
    """
    db = get_db()
    cursor = db.cursor()
    try:
        data = request.get_json()
        product_id = data.get('productId')
        action = data.get('action')

        if not product_id or not action:
            return jsonify({'error': 'Product ID and action are required.'}), 400

        if action == 'approved':
            cursor.execute(
                """UPDATE products SET approval_status='approved', is_active = TRUE, 
                   reviewed_by=%s, reviewed_at=NOW() WHERE product_id=%s""",
                (session['user_id'], product_id)
            )
            message = 'Product approved and is now active.'
        elif action == 'rejected':
            reason = data.get('reason', 'Violation of terms.')
            cursor.execute(
                """UPDATE products SET approval_status='rejected', is_active = FALSE, 
                   rejection_reason=%s, reviewed_by=%s, reviewed_at=NOW() 
                   WHERE product_id=%s""",
                (reason, session['user_id'], product_id)
            )
            message = 'Product rejected.'
        else:
            return jsonify({'error': 'Invalid action specified.'}), 400
            
        db.commit()
        # TODO: Send a notification to the seller here.
        
        return jsonify({'success': True, 'message': message})
    except Exception as e:
        db.rollback()
        current_app.logger.error(f"Error processing product approval: {e}", exc_info=True)
        return jsonify({'success': False, 'message': 'An internal server error occurred.'}), 500
    finally:
        if cursor: cursor.close()
# ---------------- ORDERS & REPORTS ----------------
@admin_bp.route('/orders')
def view_all_orders():
    db = get_db()
    cursor = db.cursor(dictionary=True)
    cursor.execute("""
        SELECT o.*, b.full_name AS buyer_name, s.full_name AS seller_name
        FROM orders o
        LEFT JOIN users b ON o.buyer_id = b.user_id
        LEFT JOIN users s ON o.seller_id = s.user_id
        ORDER BY o.created_at DESC
    """)
    orders = cursor.fetchall()
    cursor.close()
    return render_template('admin/orders.html', orders=orders)

@admin_bp.route('/reports')
def reports():
    return render_template('admin/reports.html')

# ---------------- Chart endpoints (reuse existing logic) ----------------
def group_query(db, query, label_col='label', val_col='val'):
    df = pd.read_sql(query, db)
    if df.empty:
        return {"labels": [], "values": []}
    # ensure strings for labels
    df[label_col] = df[label_col].astype(str)
    return {"labels": df[label_col].tolist(), "values": df[val_col].tolist()}

@admin_bp.route("/api/revenue")
def api_revenue():
    f = request.args.get("filter", "month")
    db = get_db()
    if f == "day":
        q = "SELECT HOUR(created_at) as label, SUM(total_amount) as val FROM orders WHERE DATE(created_at)=CURDATE() GROUP BY HOUR(created_at) ORDER BY label"
    elif f == "week":
        q = "SELECT DATE(created_at) as label, SUM(total_amount) as val FROM orders WHERE YEARWEEK(created_at)=YEARWEEK(NOW()) GROUP BY DATE(created_at) ORDER BY label"
    elif f == "year":
        q = "SELECT MONTH(created_at) as label, SUM(total_amount) as val FROM orders WHERE YEAR(created_at)=YEAR(NOW()) GROUP BY MONTH(created_at) ORDER BY label"
    else:
        q = "SELECT DATE(created_at) as label, SUM(total_amount) as val FROM orders WHERE MONTH(created_at)=MONTH(NOW()) AND YEAR(created_at)=YEAR(NOW()) GROUP BY DATE(created_at) ORDER BY label"
    return jsonify(group_query(db, q))

@admin_bp.route("/api/sales_category")
def api_sales_category():
    db = get_db()
    q = """
        SELECT IFNULL(c.name, 'Uncategorized') AS label, SUM(oi.quantity) AS val
        FROM order_items oi
        JOIN products p ON oi.product_id = p.product_id
        LEFT JOIN categories c ON p.category_id = c.category_id
        JOIN orders o ON oi.order_id = o.order_id
        WHERE MONTH(o.created_at)=MONTH(NOW()) AND YEAR(o.created_at)=YEAR(NOW())
        GROUP BY c.name
    """
    return jsonify(group_query(db, q))

@admin_bp.route("/api/orders_graph")
def api_orders_graph():
    f = request.args.get("filter", "month")
    db = get_db()
    if f == "day":
        q = "SELECT HOUR(created_at) as label, COUNT(*) as val FROM orders WHERE DATE(created_at)=CURDATE() GROUP BY HOUR(created_at) ORDER BY label"
    elif f == "week":
        q = "SELECT DATE(created_at) as label, COUNT(*) as val FROM orders WHERE YEARWEEK(created_at)=YEARWEEK(NOW()) GROUP BY DATE(created_at) ORDER BY label"
    elif f == "year":
        q = "SELECT MONTH(created_at) as label, COUNT(*) as val FROM orders WHERE YEAR(created_at)=YEAR(NOW()) GROUP BY MONTH(created_at) ORDER BY label"
    else:
        q = "SELECT DATE(created_at) as label, COUNT(*) as val FROM orders WHERE MONTH(created_at)=MONTH(NOW()) AND YEAR(created_at)=YEAR(NOW()) GROUP BY DATE(created_at) ORDER BY label"
    return jsonify(group_query(db, q))

# ---------------- ORDER MANAGEMENT (FINAL, CORRECTED API V5) ----------------

# Route to render the main order management page shell
@admin_bp.route('/orders')
def order_management():
    """Renders the main order management page shell."""
    return render_template('admin/orders.html')

# API to get all stat card data for the orders page (DEFINITIVELY FIXED QUERY)
@admin_bp.route('/api/order_stats', methods=['GET'])
def get_order_stats():
    try:
        period = request.args.get('period', 'month')
        time_filter = get_time_filter_sql(period, 'created_at') # Uses your 'created_at' column
        db = get_db()
        cursor = db.cursor(dictionary=True)
        
        # THIS IS THE PRIMARY FIX: This query now uses all the correct column names
        # you provided, including 'refund_status'. This is efficient and correct.
        query = f"""
                    SELECT
                        COUNT(order_id) AS totalOrders,
                        SUM(IF(status = 'delivered', 1, 0)) AS deliveredOrders,
                        SUM(IF(status IN ('pending', 'processed', 'shipped'), 1, 0)) AS pendingForDelivery,
                        SUM(IF(status = 'pending', 1, 0)) AS notProcessed,
                        SUM(IF(status = 'processed', 1, 0)) AS processed,
                        SUM(IF(status = 'cancelled', 1, 0)) AS cancelledOrders,
                        SUM(IF((status = 'cancelled' AND refund_status = 'processed'), 1, 0)) AS refundsProcessed
                    FROM orders
                    WHERE {time_filter};
                """
        cursor.execute(query)
        stats_data = cursor.fetchone() or {}

        stats = {
            "totalOrders": stats_data.get('totalOrders', 0) or 0,
            "deliveredOrders": stats_data.get('deliveredOrders', 0) or 0,
            "pendingForDelivery": stats_data.get('pendingForDelivery', 0) or 0,
            "pendingOrders": (stats_data.get('notProcessed', 0) or 0) + (stats_data.get('processed', 0) or 0),
            "notProcessed": stats_data.get('notProcessed', 0) or 0,
            "processed": stats_data.get('processed', 0) or 0,
            "cancelledOrders": stats_data.get('cancelledOrders', 0) or 0,
            "refundsProcessed": stats_data.get('refundsProcessed', 0) or 0,
        }
        return jsonify({"stats": stats})
    except Exception as e:
        current_app.logger.error(f"FATAL ERROR in /api/order_stats: {e}", exc_info=True)
        return jsonify({"error": "Failed to retrieve stats. Check server logs."}), 500
    finally:
        if 'cursor' in locals(): cursor.close()

# API for the main orders table (This route was already correct but is included for completeness)
@admin_bp.route('/api/orders_table', methods=['GET'])
def filter_orders_table():
    try:
        period = request.args.get('period', 'month')
        filter_by = request.args.get('filter', 'all')
        time_filter = get_time_filter_sql(period, 'o.created_at')

        specific_filter, params = "", []
        if filter_by != 'all':
            specific_filter = "AND o.status = %s"
            params.append(filter_by)

        base_query = f"""
            FROM orders o
            LEFT JOIN users buyer ON o.buyer_id = buyer.user_id
            LEFT JOIN users seller ON o.seller_id = seller.user_id
            WHERE {time_filter} {specific_filter}
        """
        data_query = f"SELECT o.order_id, o.total_amount, o.status, DATE_FORMAT(o.created_at, '%Y-%m-%d %H:%i') as order_date, buyer.full_name as buyer_name, seller.full_name as seller_name {base_query} ORDER BY o.created_at DESC"
        count_query = f"SELECT COUNT(*) as total {base_query}"
        
        result = execute_paginated_query(data_query, tuple(params), count_query, tuple(params))

        # **CRITICAL FIX:** Convert total_amount to a float before returning the JSON response.
        for row in result["data"]:
            if 'total_amount' in row and row['total_amount'] is not None:
                row['total_amount'] = float(row['total_amount'])
        
        return jsonify(result)
    except Exception as e:
        current_app.logger.error(f"FATAL ERROR in /api/orders_table: {e}", exc_info=True)
        return jsonify({"error": "An internal error occurred. Check server logs."}), 500
    
def update_order_details(order_id, status, payment_status, payment_method):
    """
    Helper function to update an order's status and payment details.
    """
    db = get_db()
    cursor = db.cursor()
    try:
        # Update the order with the new status, payment_method, and payment_status
        query = """
            UPDATE orders 
            SET status = %s, payment_status = %s, payment_method = %s
            WHERE order_id = %s
        """
        cursor.execute(query, (status, payment_status, payment_method, order_id))
        db.commit()
        return True
    except Exception as e:
        current_app.logger.error(f"Error updating order {order_id}: {e}", exc_info=True)
        db.rollback()
        return False
    finally:
        cursor.close()

@admin_bp.route('/api/process_order', methods=['POST'])
def process_order():
    """
    Endpoint for a payment gateway to notify us of a successful payment.
    This would be an internal or webhook-protected route.
    """
    data = request.get_json()
    order_id = data.get('order_id')
    
    # Assuming the payment gateway sends these details
    payment_status = data.get('payment_status', 'processed') # e.g., 'processed', 'completed'
    payment_method = data.get('payment_method', 'unknown') # e.g., 'card', 'paypal'

    if not order_id:
        return jsonify({"error": "Order ID is missing."}), 400

    success = update_order_details(order_id, 'processed', payment_status, payment_method)

    if success:
        # The order status has been updated. Now, your dashboard query will count it.
        # You could also trigger a notification for the seller here.
        return jsonify({"success": True, "message": "Order processed successfully."}), 200
    else:
        return jsonify({"success": False, "message": "Failed to update order status."}), 500

# ---------------- END OF ORDER MANAGEMENT API ----------------
