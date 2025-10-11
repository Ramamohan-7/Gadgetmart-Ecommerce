# app/routes/buyer.py
from flask import (
    Blueprint, render_template, request, flash, session, jsonify,
    current_app, url_for, redirect,request
)
from app.db import get_db, execute_paginated_query
from ..utils.decorators import login_required, role_required
from decimal import Decimal
from uuid import uuid4

# --- BLUEPRINT DEFINITION ---
buyer_bp = Blueprint('buyer', __name__, url_prefix='/buyer')


@buyer_bp.before_request
def before_request():
    """Protects all routes in this blueprint."""
    if request.endpoint and request.endpoint.startswith(buyer_bp.name + '.'):
        if 'user_id' not in session:
            flash('Please log in to access this page.', 'warning')
            return redirect(url_for('auth.login', next=request.path))
        if session.get('role') != 'buyer':
            flash('You do not have permission to access this page.', 'danger')
            return redirect(url_for('auth.profile'))


# -----------------------
# Helper functions
# -----------------------
def get_cart_totals(buyer_id):
    """
    Returns a dict with Decimal values:
    {"subtotal": Decimal, "shipping": Decimal, "total": Decimal}
    Manages its own DB cursor and only needs buyer_id.
    """
    db = get_db()
    cursor = db.cursor(dictionary=True)
    try:
        cursor.execute(
            "SELECT SUM(p.price * c.quantity) as subtotal "
            "FROM cart c JOIN products p ON c.product_id = p.product_id "
            "WHERE c.buyer_id = %s",
            (buyer_id,)
        )
        result = cursor.fetchone()
        if result and result.get('subtotal') is not None:
            # ensure Decimal type safely
            subtotal = Decimal(str(result['subtotal']))
        else:
            subtotal = Decimal('0.00')

        # shipping business rule: Rs.40 between 0 and 500, else 0
        shipping = Decimal('40.00') if (Decimal('0.00') < subtotal < Decimal('500.00')) else Decimal('0.00')
        total = subtotal + shipping

        return {"subtotal": subtotal, "shipping": shipping, "total": total}
    finally:
        if cursor:
            cursor.close()


def get_user_counts(buyer_id):
    """
    Returns a dict with ints: {"cart_count": int, "wishlist_count": int}
    Creates and closes its own cursor.
    """
    db = get_db()
    cursor = db.cursor(dictionary=True)
    try:
        cart_count = 0
        wishlist_count = 0

        cursor.execute("SELECT SUM(quantity) as count FROM cart WHERE buyer_id = %s", (buyer_id,))
        cart_result = cursor.fetchone()
        if cart_result and cart_result.get('count'):
            # SUM may return Decimal or int
            cart_count = int(cart_result['count'])

        cursor.execute("SELECT COUNT(wishlist_id) as count FROM wishlist WHERE buyer_id = %s", (buyer_id,))
        wishlist_result = cursor.fetchone()
        if wishlist_result and wishlist_result.get('count'):
            wishlist_count = int(wishlist_result['count'])

        return {"cart_count": cart_count, "wishlist_count": wishlist_count}
    finally:
        if cursor:
            cursor.close()


# -----------------------
# Page rendering routes
# -----------------------
@buyer_bp.route('/dashboard')
def dashboard():
    """Renders the main buyer dashboard page."""
    return render_template('buyer/dashboard.html')


@buyer_bp.route('/cart')
def view_cart():
    buyer_id = session['user_id']
    db = get_db()
    cursor = db.cursor(dictionary=True)
    try:
        cursor.execute(
            "SELECT p.product_id, p.name, p.price, c.quantity, p.stock_quantity, "
            "pi.image_url, "
            "(SELECT w.wishlist_id FROM wishlist w WHERE w.buyer_id = c.buyer_id AND w.product_id = c.product_id) IS NOT NULL AS in_wishlist "
            "FROM cart c JOIN products p ON c.product_id = p.product_id "
            "LEFT JOIN (SELECT product_id, image_url FROM product_images WHERE is_primary = TRUE) pi ON p.product_id = pi.product_id "
            "WHERE c.buyer_id = %s",
            (buyer_id,)
        )
        cart_items = cursor.fetchall()

        totals = get_cart_totals(buyer_id)
        counts = get_user_counts(buyer_id)
        return render_template('buyer/cart.html', cart_items=cart_items, **totals, **counts)
    finally:
        if cursor:
            cursor.close()


@buyer_bp.route('/checkout')
@login_required
@role_required('buyer')
def checkout_page():
    """Renders the checkout page, fetching all necessary data."""
    buyer_id = session['user_id']
    db = get_db()
    cursor = db.cursor(dictionary=True)
    try:
        cursor.execute("""
             SELECT p.name, p.price, c.quantity, pi.image_url
             FROM cart c JOIN products p ON c.product_id = p.product_id
             LEFT JOIN (SELECT product_id, image_url FROM product_images WHERE is_primary = TRUE) pi ON p.product_id = pi.product_id
             WHERE c.buyer_id = %s
        """, (buyer_id,))
        cart_items = cursor.fetchall()
        if not cart_items:
            flash("Your cart is empty. You cannot proceed to checkout.", "warning")
            return redirect(url_for('buyer.view_cart'))
        cursor.execute("SELECT * FROM addresses WHERE buyer_id = %s ORDER BY is_default DESC, address_id DESC", (buyer_id,))
        addresses = cursor.fetchall()
        totals = get_cart_totals(buyer_id) # Uses your new helper
        counts = get_user_counts(buyer_id) # Uses your new helper
        return render_template('buyer/checkout.html', 
                               addresses=addresses, 
                               cart_items=cart_items, 
                               **totals, 
                               **counts)
    except Exception as e:
        current_app.logger.error(f"Error loading checkout page for buyer {buyer_id}: {e}", exc_info=True)
        flash("An error occurred while preparing your checkout.", "danger")
        return redirect(url_for('buyer.view_cart'))
    finally:
        if cursor: cursor.close()


@buyer_bp.route('/wishlist')
def view_wishlist():
    buyer_id = session['user_id']
    db = get_db()
    cursor = db.cursor(dictionary=True)
    try:
        cursor.execute("""
            SELECT p.product_id, p.name, p.price, pi.image_url
            FROM wishlist w JOIN products p ON w.product_id = p.product_id
            LEFT JOIN (SELECT product_id, image_url FROM product_images WHERE is_primary = TRUE) pi
              ON p.product_id = pi.product_id
            WHERE w.buyer_id = %s
        """, (buyer_id,))
        wishlist_items = cursor.fetchall()

        counts = get_user_counts(buyer_id)
        return render_template('buyer/wishlist.html', wishlist_items=wishlist_items, **counts)
    finally:
        if cursor:
            cursor.close()


# -----------------------
# AJAX API routes
# -----------------------
@buyer_bp.route('/api/cart/add', methods=['POST'])
def add_to_cart_api():
    product_id = request.form.get('product_id', type=int)
    if not product_id:
        return jsonify({"error": "Product ID is required."}), 400

    buyer_id = session['user_id']
    db = get_db()
    cursor = db.cursor()
    try:
        query = ("INSERT INTO cart (buyer_id, product_id, quantity) VALUES (%s, %s, 1) "
                 "ON DUPLICATE KEY UPDATE quantity = quantity + 1;")
        cursor.execute(query, (buyer_id, product_id))
        db.commit()

        cursor.execute("SELECT SUM(quantity) as count FROM cart WHERE buyer_id = %s", (buyer_id,))
        row = cursor.fetchone()
        # cursor here is non-dict, fetchone returns tuple or (value,) depending on connector, be defensive
        new_count = 0
        if row:
            try:
                # row could be (count,) or {'count': n}
                new_count = int(row[0]) if isinstance(row, (list, tuple)) else int(row.get('count', 0))
            except Exception:
                new_count = 0

        return jsonify({"success": True, "message": "Product added to cart!", "cart_count": new_count})
    except Exception as e:
        db.rollback()
        current_app.logger.error(f"Cart error: {e}", exc_info=True)
        return jsonify({"success": False, "message": "Could not add item to cart."}), 500
    finally:
        if cursor:
            cursor.close()


@buyer_bp.route('/api/wishlist/toggle', methods=['POST'])
def toggle_wishlist_api():
    product_id = request.form.get('product_id', type=int)
    if not product_id:
        return jsonify({"error": "Product ID is required."}), 400

    buyer_id = session['user_id']
    db = get_db()
    cursor = db.cursor(dictionary=True)
    try:
        cursor.execute("SELECT wishlist_id FROM wishlist WHERE buyer_id = %s AND product_id = %s", (buyer_id, product_id))
        item = cursor.fetchone()
        if item:
            cursor.execute("DELETE FROM wishlist WHERE wishlist_id = %s", (item['wishlist_id'],))
            message, added = "Removed from Wishlist", False
        else:
            cursor.execute("INSERT INTO wishlist (buyer_id, product_id) VALUES (%s, %s)", (buyer_id, product_id))
            message, added = "Added to Wishlist!", True

        db.commit()

        cursor.execute("SELECT COUNT(wishlist_id) as count FROM wishlist WHERE buyer_id = %s", (buyer_id,))
        wishlist_count_row = cursor.fetchone()
        wishlist_count = int(wishlist_count_row['count']) if wishlist_count_row and wishlist_count_row.get('count') else 0

        return jsonify({"success": True, "message": message, "added": added, "wishlist_count": wishlist_count})
    except Exception as e:
        db.rollback()
        current_app.logger.error(f"Wishlist error: {e}", exc_info=True)
        return jsonify({"error": "Could not update wishlist."}), 500
    finally:
        if cursor:
            cursor.close()


@buyer_bp.route('/api/wishlist/status')
def get_wishlist_status_api():
    buyer_id = session['user_id']
    db = get_db()
    cursor = db.cursor(dictionary=True)
    try:
        cursor.execute("SELECT product_id FROM wishlist WHERE buyer_id = %s", (buyer_id,))
        rows = cursor.fetchall()
        wishlist_ids = [r['product_id'] for r in rows] if rows else []
        return jsonify({"wishlist": wishlist_ids})
    finally:
        if cursor:
            cursor.close()


@buyer_bp.route('/api/cart/update', methods=['POST'])
def update_cart_api():
    product_id = request.form.get('product_id', type=int)
    quantity = request.form.get('quantity', type=int)

    if not all([product_id is not None, quantity is not None]):
        return jsonify({"error": "Product ID and quantity are required."}), 400

    if quantity < 1:
        # call remove helper directly
        return remove_from_cart_api(product_id)

    buyer_id = session['user_id']
    db = get_db()
    cursor = db.cursor(dictionary=True)
    try:
        cursor.execute("SELECT stock_quantity FROM products WHERE product_id = %s", (product_id,))
        product = cursor.fetchone()
        current_stock = product['stock_quantity'] if product and product.get('stock_quantity') is not None else 0
        if not product or quantity > current_stock:
            return jsonify({"error": "Requested quantity exceeds available stock.", "stock": current_stock}), 409

        cursor.execute("UPDATE cart SET quantity = %s WHERE buyer_id = %s AND product_id = %s", (quantity, buyer_id, product_id))
        db.commit()

        totals = get_cart_totals(buyer_id)

        cursor.execute("SELECT SUM(quantity) as count FROM cart WHERE buyer_id = %s", (buyer_id,))
        cart_count_row = cursor.fetchone()
        cart_count = int(cart_count_row['count']) if cart_count_row and cart_count_row.get('count') else 0

        # convert Decimal totals to strings (templates expect Decimal) or to float for JSON clients
        return jsonify({
            "success": True,
            "message": "Cart updated.",
            "totals": {"subtotal": str(totals['subtotal']), "shipping": str(totals['shipping']), "total": str(totals['total'])},
            "cart_count": cart_count
        })
    except Exception as e:
        db.rollback()
        current_app.logger.error(f"Cart update error: {e}", exc_info=True)
        return jsonify({"error": "Could not update cart."}), 500
    finally:
        if cursor:
            cursor.close()


@buyer_bp.route('/api/cart/remove', methods=['POST'])
def remove_from_cart_api(product_id=None):
    if not product_id:
        product_id = request.form.get('product_id', type=int)
    if not product_id:
        return jsonify({"error": "Product ID is required."}), 400

    buyer_id = session['user_id']
    db = get_db()
    cursor = db.cursor()
    try:
        cursor.execute("DELETE FROM cart WHERE buyer_id = %s AND product_id = %s", (buyer_id, product_id))
        db.commit()

        totals = get_cart_totals(buyer_id)

        cursor.execute("SELECT SUM(quantity) as count FROM cart WHERE buyer_id = %s", (buyer_id,))
        row = cursor.fetchone()
        cart_count = 0
        if row:
            try:
                cart_count = int(row[0]) if isinstance(row, (list, tuple)) else int(row.get('count', 0))
            except Exception:
                cart_count = 0

        return jsonify({
            "success": True,
            "message": "Item removed.",
            "totals": {"subtotal": str(totals['subtotal']), "shipping": str(totals['shipping']), "total": str(totals['total'])},
            "cart_count": cart_count
        })
    except Exception as e:
        db.rollback()
        current_app.logger.error(f"Remove from cart error: {e}", exc_info=True)
        return jsonify({"error": "Could not remove item."}), 500
    finally:
        if cursor:
            cursor.close()


@buyer_bp.route('/api/cart/move_to_wishlist', methods=['POST'])
def move_to_wishlist_api():
    product_id = request.form.get('product_id', type=int)
    if not product_id:
        return jsonify({"error": "Product ID is required."}), 400

    buyer_id = session['user_id']
    db = get_db()
    cursor = db.cursor()
    try:
        # Insert IGNORE to not duplicate, then remove from cart
        cursor.execute("INSERT IGNORE INTO wishlist (buyer_id, product_id) VALUES (%s, %s)", (buyer_id, product_id))
        cursor.execute("DELETE FROM cart WHERE buyer_id = %s AND product_id = %s", (buyer_id, product_id))
        db.commit()

        totals = get_cart_totals(buyer_id)
        counts = get_user_counts(buyer_id)

        return jsonify({
            "success": True,
            "message": "Moved to Wishlist",
            "totals": {"subtotal": str(totals['subtotal']), "shipping": str(totals['shipping']), "total": str(totals['total'])},
            **counts
        })
    except Exception as e:
        db.rollback()
        current_app.logger.error(f"Move to wishlist error: {e}", exc_info=True)
        return jsonify({"error": "Operation failed."}), 500
    finally:
        if cursor:
            cursor.close()


@buyer_bp.route('/api/addresses')
def get_addresses_api():
    """API to fetch all addresses for the logged-in buyer."""
    buyer_id = session['user_id']
    db = get_db()
    cursor = db.cursor(dictionary=True)
    try:
        cursor.execute("SELECT * FROM addresses WHERE buyer_id = %s ORDER BY is_default DESC, address_id DESC", (buyer_id,))
        addresses = cursor.fetchall()
        return jsonify({"success": True, "addresses": addresses})
    except Exception as e:
        current_app.logger.error(f"Error fetching addresses: {e}", exc_info=True)
        return jsonify({"error": "Could not load addresses."}), 500
    finally:
        if cursor:
            cursor.close()


@buyer_bp.route('/api/address/save', methods=['POST'])
@login_required
@role_required('buyer')
def save_address_api():
    """API to add a new address or update an existing one."""
    buyer_id = session['user_id']
    data = request.get_json() or {}
    address_id = data.get('address_id')

    address_line1 = data.get('address_line1')
    address_line2 = data.get('address_line2')
    city = data.get('city')
    state = data.get('state')
    country = data.get('country')
    zip_code = data.get('zip_code')

    # Validate presence of all required fields
    if not all([address_line1, city, state, country, zip_code]):
        return jsonify({"error": "All address fields are required."}), 400

    db = get_db()
    cursor = db.cursor()
    try:
        if address_id:
            sql = """UPDATE addresses SET address_line1=%s, address_line2=%s, city=%s, state=%s,
                     country=%s, zip_code=%s WHERE address_id=%s AND buyer_id=%s"""
            params = (address_line1, address_line2, city, state, country, zip_code, address_id, buyer_id)
        else:
            sql = """INSERT INTO addresses (buyer_id, address_line1, address_line2, city, state, country, zip_code)
                     VALUES (%s, %s, %s, %s, %s, %s, %s)"""
            params = (buyer_id, address_line1, address_line2, city, state, country, zip_code)

        cursor.execute(sql, params)
        db.commit()
        return jsonify({"success": True, "message": "Address saved successfully."})
    except Exception as e:
        db.rollback()
        current_app.logger.error(f"Error saving address: {e}", exc_info=True)
        return jsonify({"error": "Could not save address."}), 500
    finally:
        if cursor:
            cursor.close()



def get_cart_totals_for_order(buyer_id, cursor):
    """
    Calculates subtotal, shipping, and total for a buyer's cart.
    It now accepts and uses an existing cursor to avoid issues with transactions.
    """
    cursor.execute(
        "SELECT SUM(p.price * c.quantity) as subtotal "
        "FROM cart c JOIN products p ON c.product_id = p.product_id "
        "WHERE c.buyer_id = %s",
        (buyer_id,)
    )
    result = cursor.fetchone()
    if result and result.get('subtotal') is not None:
        subtotal = Decimal(str(result['subtotal']))
    else:
        subtotal = Decimal('0.00')

    shipping = Decimal('40.00') if (Decimal('0.00') < subtotal < Decimal('500.00')) else Decimal('0.00')
    total = subtotal + shipping

    return {"subtotal": subtotal, "shipping": shipping, "total": total}


@buyer_bp.route('/api/create_order', methods=['POST'])
@login_required
@role_required('buyer')
def create_order_api():
    """
    Handles checkout. If stock is insufficient for an item, it adjusts the quantity
    to what is available and notifies the user in the success response.
    """
    buyer_id = session['user_id']
    db = get_db()
    cursor = db.cursor(dictionary=True)
    try:
        data = request.get_json() or {}
        address_id = data.get('address_id')
        payment_method = data.get('payment_method')

        if not address_id or not payment_method:
            return jsonify({"error": "A shipping address and payment method are required."}), 400

        # Fetch and validate address (no changes here)
        cursor.execute("SELECT * FROM addresses WHERE address_id = %s AND buyer_id = %s", (address_id, buyer_id))
        address_obj = cursor.fetchone()
        if not address_obj:
            return jsonify({"error": "Invalid address selected."}), 400
        
        address_line2 = f", {address_obj.get('address_line2')}" if address_obj.get('address_line2') else ""
        shipping_address_text = f"{address_obj.get('address_line1')}{address_line2}, {address_obj.get('city')}, {address_obj.get('state')} - {address_obj.get('zip_code')}, {address_obj.get('country')}"

        # Fetch cart items for processing
        cursor.execute(
            "SELECT c.product_id, c.quantity, p.name, p.price, p.seller_id, p.stock_quantity "
            "FROM cart c JOIN products p ON c.product_id = p.product_id "
            "WHERE c.buyer_id = %s FOR UPDATE",
            (buyer_id,)
        )
        cart_items = cursor.fetchall()
        if not cart_items:
            return jsonify({"error": "Your cart is empty."}), 400

        # --- MODIFICATION: Intelligent Stock Check and Quantity Adjustment ---
        adjusted_items = []
        adjustment_warnings = []
        
        for item in cart_items:
            # If product is completely out of stock, skip it.
            if item['stock_quantity'] <= 0:
                adjustment_warnings.append(f"'{item['name']}' is out of stock and was removed from your order.")
                continue # Skip this item

            # If requested quantity is more than available stock, adjust it.
            if item['quantity'] > item['stock_quantity']:
                adjustment_warnings.append(
                    f"Only {item['stock_quantity']} of '{item['name']}' were available. Your order quantity has been adjusted."
                )
                item['quantity'] = item['stock_quantity'] # Adjust quantity to max available
            
            adjusted_items.append(item)

        # If all items were out of stock, the order cannot be placed.
        if not adjusted_items:
            db.rollback()
            # Join all warnings into a single message
            final_warning_message = " ".join(adjustment_warnings)
            return jsonify({"error": f"Could not place order. {final_warning_message}"}), 409
        
        # --- Continue with the 'adjusted_items' list ---
        # Recalculate totals based on potentially adjusted quantities
        subtotal = sum(Decimal(str(item['price'])) * item['quantity'] for item in adjusted_items)
        shipping = Decimal('40.00') if (Decimal('0.00') < subtotal < Decimal('500.00')) else Decimal('0.00')
        total = subtotal + shipping

        order_number = str(uuid4())[:20]
        seller_id = adjusted_items[0]['seller_id']
        payment_status = 'pending' if payment_method.lower() in ['cod', 'cash on delivery'] else 'completed'

        cursor.execute(
            "INSERT INTO orders (order_number, buyer_id, seller_id, total_amount, shipping_address, payment_method, status, payment_status) "
            "VALUES (%s, %s, %s, %s, %s, %s, 'pending', %s)",
            (order_number, buyer_id, seller_id, total, shipping_address_text, payment_method, payment_status)
        )
        order_id = cursor.lastrowid

        order_items_to_insert = [
            (order_id, item['product_id'], item['quantity'], item['price'], Decimal(str(item['price'])) * item['quantity'])
            for item in adjusted_items
        ]
        cursor.executemany("INSERT INTO order_items (order_id, product_id, quantity, unit_price, total_price) VALUES (%s, %s, %s, %s, %s)", order_items_to_insert)

        cursor.execute("DELETE FROM cart WHERE buyer_id = %s", (buyer_id,))
        db.commit()

        # Combine warnings into a single string for the JSON response
        final_warning_message = " ".join(adjustment_warnings) if adjustment_warnings else None

        # TODO: Send order confirmation email here
        
        return jsonify({
            "success": True, 
            "message": "Your order has been placed successfully!", 
            "order_id": order_id,
            "warning": final_warning_message # Send warning to the frontend
        }), 201

    except Exception as e:
        db.rollback()
        current_app.logger.error(f"Order creation error for buyer {buyer_id}: {e}", exc_info=True)
        return jsonify({"error": "An internal server error occurred."}), 500
    finally:
        if cursor: cursor.close()


@buyer_bp.route('/orders')
@login_required
@role_required('buyer')
def orders():
    """
    Renders the list of all orders placed by the current buyer.
    """
    buyer_id = session['user_id']
    db = get_db()
    cursor = db.cursor(dictionary=True)
    try:
        cursor.execute("""
            SELECT 
                o.order_id, o.total_amount, o.status, o.created_at,
                s_user.full_name as seller_name
            FROM orders o
            JOIN users s_user ON o.seller_id = s_user.user_id
            WHERE o.buyer_id = %s 
            ORDER BY o.created_at DESC
        """, (buyer_id,))
        order_list = cursor.fetchall()

        counts = get_user_counts(buyer_id)
        # Pass the 'order_list' which contains the 'order_id' for each order
        return render_template('buyer/orders.html', orders=order_list, **counts)
    except Exception as e:
        current_app.logger.error(f"Error fetching orders for buyer {buyer_id}: {e}", exc_info=True)
        flash("Could not retrieve your order history.", "danger")
        return redirect(url_for('auth.homepage'))
    finally:
        if cursor:
            cursor.close()

@buyer_bp.route('/order/<int:order_id>')
@login_required
@role_required('buyer')
def order_detail(order_id):
    """
    Renders the detailed view of a single order, ensuring it belongs to the logged-in buyer.
    """
    buyer_id = session['user_id']
    db = get_db()
    cursor = db.cursor(dictionary=True)
    try:
        cursor.execute("""
            SELECT o.*, s_user.full_name as seller_name
            FROM orders o 
            JOIN users s_user ON o.seller_id = s_user.user_id
            WHERE o.order_id = %s AND o.buyer_id = %s
        """, (order_id, buyer_id))
        order = cursor.fetchone()

        if not order:
            flash('Order not found or you do not have permission to view it.', 'danger')
            return redirect(url_for('buyer.orders'))

        cursor.execute("""
            SELECT oi.quantity, oi.total_price, p.name, pi.image_url
            FROM order_items oi
            JOIN products p ON oi.product_id = p.product_id
            LEFT JOIN (
                SELECT product_id, image_url 
                FROM product_images WHERE is_primary = TRUE
            ) pi ON p.product_id = pi.product_id
            WHERE oi.order_id = %s
        """, (order_id,))
        items = cursor.fetchall()

        counts = get_user_counts(buyer_id)
        return render_template('buyer/order_detail.html', order=order, items=items, **counts)
    except Exception as e:
        current_app.logger.error(f"Error fetching order detail for order {order_id}: {e}", exc_info=True)
        flash("Could not retrieve the order details.", "danger")
        return redirect(url_for('buyer.orders'))
    finally:
        if cursor:
            cursor.close()


# -----------------------
# Dashboard API helpers
# -----------------------
def get_time_filter_sql(period, date_column='created_at'):
    """
    Returns a SQL WHERE clause string for a given time period.
    """
    if period == 'week':
        return f"YEARWEEK({date_column}, 1) = YEARWEEK(NOW(), 1)"
    elif period == 'year':
        return f"YEAR({date_column}) = YEAR(NOW())"
    # Default to 'month'
    return f"YEAR({date_column}) = YEAR(NOW()) AND MONTH({date_column}) = MONTH(NOW())"


@buyer_bp.route('/api/dashboard/stats')
@login_required
@role_required('buyer')
def get_buyer_stats():
    """Fetches all statistical data for the buyer dashboard stat cards."""
    cursor = None
    try:
        buyer_id = session['user_id']
        period = request.args.get('period', 'month')
        time_filter = get_time_filter_sql(period, 'created_at')
        db = get_db()
        cursor = db.cursor(dictionary=True)

        query = f"""
            SELECT
                COALESCE(SUM(total_amount), 0) as totalSpent,
                COUNT(order_id) as totalOrders,
                SUM(IF(status IN ('pending', 'processed', 'shipped'), 1, 0)) as inProgress,
                SUM(IF(status = 'delivered', 1, 0)) as delivered
            FROM orders
            WHERE buyer_id = %s AND {time_filter};
        """
        cursor.execute(query, (buyer_id,))
        stats = cursor.fetchone() or {}

        # Ensure numeric types are safe for JSON (floats/ints)
        total_spent = float(stats.get('totalSpent') or 0)
        return jsonify({
            "totalSpent": total_spent,
            "totalOrders": int(stats.get('totalOrders') or 0),
            "inProgress": int(stats.get('inProgress') or 0),
            "delivered": int(stats.get('delivered') or 0),
        })
    except Exception as e:
        current_app.logger.error(f"Error fetching buyer stats: {e}", exc_info=True)
        return jsonify({"error": "Failed to retrieve stats"}), 500
    finally:
        if cursor:
            cursor.close()

@buyer_bp.route('/api/dashboard/category_spending')
@login_required
@role_required('buyer')
def get_category_spending_chart():
    """Fetches data for the category-wise spending pie chart with corrected JOIN logic."""
    cursor = None
    try:
        buyer_id = session['user_id']
        period = request.args.get('period', 'month')
        time_filter = get_time_filter_sql(period, 'o.created_at')
        db = get_db()
        cursor = db.cursor(dictionary=True)
        
        # FIX: Corrected JOIN logic to fetch category name correctly
        query = f"""
            SELECT 
                c.name as label, 
                SUM(oi.unit_price * oi.quantity) as value
            FROM orders o
            JOIN order_items oi ON o.order_id = oi.order_id
            JOIN products p ON oi.product_id = p.product_id
            JOIN subcategories sc ON p.subcategory_id = sc.subcategory_id
            JOIN categories c ON sc.category_id = c.category_id
            WHERE o.buyer_id = %s AND {time_filter}
            GROUP BY c.category_id, c.name
            HAVING value > 0
            ORDER BY value DESC;
        """
        cursor.execute(query, (buyer_id,))
        data = cursor.fetchall()
        
        return jsonify({
            "labels": [row['label'] for row in data],
            "values": [float(row['value']) for row in data]
        })
    except Exception as e:
        current_app.logger.error(f"Error fetching category spending: {e}", exc_info=True)
        return jsonify({"labels": [], "values": []}), 500
    finally:
        if cursor: cursor.close()


@buyer_bp.route('/api/dashboard/monthly_spending')
@login_required
@role_required('buyer')
def get_monthly_spending_chart():
    """Fetches data for the monthly spending line chart for the last 12 months."""
    cursor = None
    try:
        buyer_id = session['user_id']
        db = get_db()
        cursor = db.cursor(dictionary=True)
        
        # Corrected SQL query to use standard functions and prevent crashes
        query = """
            SELECT
                DATE_FORMAT(created_at, '%%b %%Y') as label,
                SUM(total_amount) as value
            FROM orders
            WHERE buyer_id = %s
              AND status NOT IN ('pending', 'cancelled')
              AND created_at >= DATE_SUB(NOW(), INTERVAL 12 MONTH)
            GROUP BY label
            ORDER BY MIN(created_at) ASC;
        """
        cursor.execute(query, (buyer_id,))
        data = cursor.fetchall()
        
        # Safely convert Decimal values to floats for JSON serialization
        return jsonify({
            "labels": [row['label'] for row in data],
            "values": [float(row['value']) for row in data]
        })
    except Exception as e:
        # Log the specific error for debugging
        current_app.logger.error(f"Error fetching monthly spending chart: {e}", exc_info=True)
        # Return an empty JSON object to prevent the frontend from crashing
        return jsonify({"labels": [], "values": []}), 500
    finally:
        if cursor: 
            cursor.close()


@buyer_bp.route('/api/orders_table')
@login_required
@role_required('buyer')
def get_buyer_orders_table():
    """
    API endpoint to fetch the buyer's orders with filtering and pagination,
    specifically for the dashboard's recent orders table.
    """
    try:
        buyer_id = session['user_id']
        filter_by = request.args.get('filter', 'all')

        specific_filter = ""
        params = [buyer_id]
        if filter_by != 'all':
            specific_filter = "AND o.status = %s"
            params.append(filter_by)

        base_query = f"""
            FROM orders o
            JOIN users seller ON o.seller_id = seller.user_id
            WHERE o.buyer_id = %s {specific_filter}
        """

        data_query = (
            "SELECT o.order_id, o.total_amount, o.status, "
            "DATE_FORMAT(o.created_at, '%Y-%m-%d %H:%i') as order_date, seller.full_name as seller_name "
            + base_query +
            " ORDER BY o.created_at DESC"
        )

        count_query = "SELECT COUNT(*) as total " + base_query

        # execute_paginated_query expects (data_query, params_for_data, count_query, params_for_count)
        return jsonify(execute_paginated_query(data_query, tuple(params), count_query, tuple(params)))
    except Exception as e:
        current_app.logger.error(f"Error fetching buyer orders table: {e}", exc_info=True)
        return jsonify({"error": "An internal server error occurred."}), 500

@buyer_bp.route('/buy-now/<int:product_id>/<int:quantity>')
@login_required
@role_required('buyer')
def buy_now_for_product(product_id, quantity):
    """
    Handles the 'Buy Now' action by clearing the cart, adding the specified product,
    and redirecting to the checkout page.
    """
    buyer_id = session['user_id']
    db = get_db()
    cursor = db.cursor()
    try:
        # Clear the current cart
        cursor.execute("DELETE FROM cart WHERE buyer_id = %s", (buyer_id,))
        
        # Add the single 'Buy Now' product to the cart
        cursor.execute("INSERT INTO cart (buyer_id, product_id, quantity) VALUES (%s, %s, %s)",
                       (buyer_id, product_id, quantity))
        db.commit()
        
        flash("Proceeding to checkout with your selected item.", "success")
        return redirect(url_for('buyer.checkout_page'))
    except Exception as e:
        db.rollback()
        current_app.logger.error(f"Error in buy-now for product {product_id}: {e}", exc_info=True)
        flash("An error occurred. Please try again.", "danger")
        return redirect(url_for('auth.product_detail_page', product_id=product_id))
    finally:
        cursor.close()

@buyer_bp.route('/api/cancel_order', methods=['POST'])
def cancel_order_api():
    buyer_id = session.get('user_id')
    data = request.get_json() or {}
    order_id = data.get('order_id')

    if not order_id:
        return jsonify({"error": "Order ID is required."}), 400

    db = get_db()
    cursor = db.cursor(dictionary=True)

    try:
        # Check if the order belongs to the buyer and can be canceled (e.g., status is 'pending')
        cursor.execute("SELECT status FROM orders WHERE order_id = %s AND buyer_id = %s", (order_id, buyer_id))
        order = cursor.fetchone()
        if not order or order['status'] != 'pending':
            return jsonify({"error": "Order cannot be canceled."}), 400

        # --- NEW LOGIC: Restore product stock
        cursor.execute("SELECT product_id, quantity FROM order_items WHERE order_id = %s", (order_id,))
        items = cursor.fetchall()
        for item in items:
            cursor.execute(
                "UPDATE products SET stock_quantity = stock_quantity + %s WHERE product_id = %s",
                (item['quantity'], item['product_id'])
            )

        # Update the order status to 'cancelled'
        cursor.execute(
            "UPDATE orders SET status = 'cancelled' WHERE order_id = %s",
            (order_id,)
        )
        db.commit()

        return jsonify({"success": True, "message": "Order has been canceled and stock restored."}), 200

    except Exception as e:
        db.rollback()
        return jsonify({"error": str(e)}), 500
    finally:
        cursor.close()