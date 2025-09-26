# app/routes/seller.py

from flask import Blueprint, render_template, request, flash, session, jsonify, current_app, url_for, redirect
from app.db import get_db
from ..utils.decorators import seller_required
from ..routes.admin import get_time_filter_sql, execute_paginated_query
from app.utils.uploads import save_image
from .auth import send_email
import mysql.connector
import json

# --- BLUEPRINT DEFINITION ---
seller_bp = Blueprint('seller', __name__, url_prefix='/seller')

# --- Note: The @seller_bp.before_request middleware has been removed.
# Security is now handled by the @seller_required decorator on each route.

# --- PAGE RENDERING ROUTES ---
@seller_bp.route('/dashboard')
@seller_required
def dashboard():
    """Renders the seller dashboard page."""
    return render_template('seller/dashboard.html')

@seller_bp.route('/products')
@seller_required
def seller_products():
    """Renders the 'My Products' page for the seller."""
    return render_template('seller/products.html')

@seller_bp.route('/orders')
@seller_required
def seller_orders():
    """Renders the 'My Orders' page for the seller."""
    return render_template('seller/orders.html')

@seller_bp.route('/order/<order_id>') 
@seller_required
def order_detail(order_id):
    """
    Renders the detailed view of a single order for a seller,
    ensuring the order belongs to them.
    """
    try:
        order_id_int = int(order_id) 
    except ValueError:
        
        flash('Invalid Order ID.', 'danger')
        return redirect(url_for('seller.seller_orders'))

    seller_id = session['user_id']
    db = get_db()
    cursor = db.cursor(dictionary=True)
    try:
        # Fetch the main order details, including the buyer's name
        cursor.execute("""
            SELECT o.*, b_user.full_name as buyer_name
            FROM orders o 
            JOIN users b_user ON o.buyer_id = b_user.user_id
            WHERE o.order_id = %s AND o.seller_id = %s
        """, (order_id_int, seller_id)) # Use the integer version for the query
        order = cursor.fetchone()
        
        if not order:
            flash('Order not found or you do not have permission to view it.', 'danger')
            return redirect(url_for('seller.seller_orders'))

        # Fetch all items for this order, including their primary image
        cursor.execute("""
            SELECT oi.quantity, oi.unit_price as price, p.name, pi.image_url
            FROM order_items oi
            JOIN products p ON oi.product_id = p.product_id
            LEFT JOIN (
                SELECT product_id, image_url 
                FROM product_images WHERE is_primary = TRUE
            ) pi ON p.product_id = pi.product_id
            WHERE oi.order_id = %s
        """, (order_id_int,)) # Use the integer version here too
        items = cursor.fetchall()
        
        return render_template('seller/order_detail.html', order=order, items=items)

    except Exception as e:
        current_app.logger.error(f"Error fetching order detail for seller {seller_id}, order {order_id_int}: {e}", exc_info=True)
        flash("Could not retrieve the order details.", "danger")
        return redirect(url_for('seller.seller_orders'))
    finally:
        if cursor: cursor.close()

@seller_bp.route('/add_product', methods=['GET', 'POST'])
@seller_required
def add_product():
    """
    Handles both displaying the 'Add Product' form (GET) and
    processing the form submission (POST).
    """
    if request.method == 'GET':
        return render_template('seller/add_product.html')

    # --- HANDLE FORM SUBMISSION (POST Request) ---
    if request.method == 'POST':
        db = get_db()
        cursor = db.cursor(dictionary=True)
        try:
            seller_id = session['user_id']
            # --- 1. Data Extraction ---
            name = request.form.get('name')
            brand = request.form.get('brand')
            price = request.form.get('price')
            stock_quantity = request.form.get('stock_quantity')
            subcategory_id = request.form.get('subcategory_id', type=int)
            description = request.form.get('description')
            sku = request.form.get('sku')
            length_cm = request.form.get('length_cm') or None
            width_cm = request.form.get('width_cm') or None
            height_cm = request.form.get('height_cm') or None
            weight_kg = request.form.get('weight_kg') or None

            # --- 2. Validation ---
            if not all([name, brand, price, stock_quantity, subcategory_id]):
                return jsonify({"error": "Please fill all required basic info fields."}), 400
            images = request.files.getlist('product_images')
            if not images or images[0].filename == '':
                return jsonify({"error": "At least one image is required."}), 400
            
            # --- 3. Look up parent category_id ---
            cursor.execute("SELECT category_id FROM subcategories WHERE subcategory_id = %s", (subcategory_id,))
            cat_data = cursor.fetchone()
            category_id = cat_data['category_id'] if cat_data else None
            if not category_id:
                return jsonify({"error": "Invalid subcategory selected."}), 400

            # --- 4. Database Transaction ---
            # THIS IS THE PRIMARY FIX: `is_active` is explicitly set to FALSE
            sql = """
                INSERT INTO products 
                (seller_id, category_id, subcategory_id, name, description, brand, 
                 price, stock_quantity, sku, length_cm, width_cm, height_cm, weight_kg, 
                 approval_status, is_active, last_deactivated_by)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'pending', FALSE, NULL)
            """
            values = (
                seller_id, category_id, subcategory_id, name, description, brand, 
                price, stock_quantity, sku, length_cm, width_cm, height_cm, weight_kg
            )
            cursor.execute(sql, values)
            product_id = cursor.lastrowid
            
            # --- 5. Image and Spec Insertion (Unchanged) ---
            for i, image_file in enumerate(images):
                if image_file:
                    filename = save_image(image_file, subfolder='product_images')
                    is_primary = (i == 0)
                    cursor.execute("INSERT INTO product_images (product_id, image_url, is_primary, display_order) VALUES (%s, %s, %s, %s)", (product_id, filename, is_primary, i))
            
            spec_keys = request.form.getlist('spec_key[]')
            spec_values = request.form.getlist('spec_value[]')
            if len(spec_keys) == len(spec_values):
                specs_to_insert = [(product_id, key.strip(), value.strip(), i) for i, (key, value) in enumerate(zip(spec_keys, spec_values)) if key.strip() and value.strip()]
                if specs_to_insert:
                    cursor.executemany("INSERT INTO product_specifications (product_id, spec_key, spec_value, display_order) VALUES (%s, %s, %s, %s)", specs_to_insert)
            
            db.commit()
            flash('Product submitted for approval successfully!', 'success')
            return jsonify({"message": "Product submitted successfully!", "redirect_url": url_for('seller.seller_products')}), 200

        except Exception as e:
            if db: db.rollback()
            current_app.logger.error(f"Error adding product: {e}", exc_info=True)
            return jsonify({"error": "An internal server error occurred."}), 500
        finally:
            if cursor: cursor.close()

# --- AJAX API ROUTES ---
@seller_bp.route('/api/stats')
@seller_required
def get_seller_stats():
    """API for the main seller dashboard stat cards."""
    cursor = None
    try:
        seller_id = session['user_id']
        period = request.args.get('period', 'month')
        db = get_db()
        cursor = db.cursor(dictionary=True)
        time_filter_orders = get_time_filter_sql(period, 'created_at')
        time_filter_products = get_time_filter_sql(period, 'created_at')

        query = f"""
            SELECT
                (SELECT COALESCE(SUM(total_amount), 0) FROM orders WHERE seller_id = %s AND status = 'delivered' AND {time_filter_orders}) as totalRevenue,
                (SELECT COUNT(*) FROM products WHERE seller_id = %s AND {time_filter_products}) as totalProducts,
                (SELECT COUNT(*) FROM products WHERE seller_id = %s AND is_active = 1 AND approval_status = 'approved') as activeProducts,
                (SELECT COUNT(*) FROM orders WHERE seller_id = %s AND {time_filter_orders}) as ordersReceived,
                (SELECT COUNT(*) FROM orders WHERE seller_id = %s AND status = 'processed' AND {time_filter_orders}) as processedOrders,
                (SELECT COUNT(*) FROM orders WHERE seller_id = %s AND status = 'pending' AND {time_filter_orders}) as pendingOrders,
                (SELECT COUNT(*) FROM products WHERE seller_id = %s AND stock_quantity < 10 AND is_active = 1) as lowStockCount
        """
        params = (seller_id, seller_id, seller_id, seller_id, seller_id, seller_id, seller_id)
        cursor.execute(query, params)
        stats_data = cursor.fetchone()

        stats = {
            "totalRevenue": float(stats_data.get('totalRevenue', 0) or 0),
            "totalProducts": stats_data.get('totalProducts', 0) or 0,
            "activeProducts": stats_data.get('activeProducts', 0) or 0,
            "inactiveProducts": (stats_data.get('totalProducts', 0) or 0) - (stats_data.get('activeProducts', 0) or 0),
            "ordersReceived": stats_data.get('ordersReceived', 0) or 0,
            "processedOrders": stats_data.get('processedOrders', 0) or 0,
            "pendingOrders": stats_data.get('pendingOrders', 0) or 0,
            "lowStockCount": stats_data.get('lowStockCount', 0) or 0
        }
        return jsonify({"stats": stats})
    except Exception as e:
        current_app.logger.error(f"Error fetching seller stats: {e}", exc_info=True)
        return jsonify({"error": "Failed to retrieve stats"}), 500
    finally:
        if cursor: cursor.close()

@seller_bp.route('/api/products_page_stats')
@seller_required
def get_products_page_stats():
    """API for the 'My Products' page stat cards."""
    cursor = None
    try:
        seller_id = session['user_id']
        db = get_db()
        cursor = db.cursor(dictionary=True)
        query = """
            SELECT
                COUNT(product_id) AS totalProducts,
                SUM(IF(is_active = 1 AND approval_status = 'approved', 1, 0)) AS activeProducts,
                SUM(IF(approval_status = 'pending', 1, 0)) AS pendingApproval,
                SUM(IF(approval_status = 'rejected', 1, 0)) AS rejectedProducts,
                SUM(IF(stock_quantity < 10 AND is_active = 1, 1, 0)) as lowStock
            FROM products WHERE seller_id = %s;
        """
        cursor.execute(query, (seller_id,))
        stats_data = cursor.fetchone() or {}
        stats = {
            "totalProducts": stats_data.get('totalProducts', 0) or 0,
            "activeProducts": stats_data.get('activeProducts', 0) or 0,
            "pendingApproval": stats_data.get('pendingApproval', 0) or 0,
            "rejectedProducts": stats_data.get('rejectedProducts', 0) or 0,
            "lowStock": stats_data.get('lowStock', 0) or 0,
        }
        return jsonify({"stats": stats})
    except Exception as e:
        current_app.logger.error(f"Error fetching product page stats: {e}", exc_info=True)
        return jsonify({"error": "Failed to retrieve stats"}), 500
    finally:
        if cursor: cursor.close()

@seller_bp.route('/api/products_table')
@seller_required
def get_seller_products_table():
    """API for the 'My Products' page table, now including the image and filters."""
    cursor = None
    try:
        seller_id = session['user_id']
        filter_by = request.args.get('filter', 'all')
        
        specific_filter, params = "", [seller_id]

        if filter_by == 'low_stock':
            specific_filter = "AND p.stock_quantity < 10 AND p.is_active = 1"
        elif filter_by in ['active', 'inactive']:
            specific_filter = "AND p.is_active = %s"
            params.append(1 if filter_by == 'active' else 0)
        elif filter_by in ['pending', 'approved', 'rejected']:
            specific_filter = "AND p.approval_status = %s"
            params.append(filter_by)

        base_query = f"""
            FROM products p
            LEFT JOIN (SELECT product_id, image_url FROM product_images WHERE is_primary = TRUE) pi ON p.product_id = pi.product_id
            WHERE p.seller_id = %s {specific_filter}
        """
        data_query = f"SELECT p.product_id, p.name, p.price, p.stock_quantity, p.is_active, p.approval_status, p.last_deactivated_by, pi.image_url {base_query} ORDER BY p.created_at DESC"
        count_query = f"SELECT COUNT(*) as total {base_query}"
        
        return jsonify(execute_paginated_query(data_query, tuple(params), count_query, tuple(params)))
    except Exception as e:
        current_app.logger.error(f"Error fetching seller products table: {e}", exc_info=True)
        return jsonify({"error": "An internal server error occurred."}), 500
    finally:
        if cursor: cursor.close()


@seller_bp.route('/api/orders/stats')
@seller_required
def get_seller_order_stats():
    """Fetches all statistical data for the order management page stat cards."""
    seller_id = session['user_id']
    db = get_db()
    cursor = db.cursor(dictionary=True)
    try:
        query = """
            SELECT
                COUNT(order_id) as totalRequests,
                SUM(IF(status != 'pending' AND status != 'cancelled', 1, 0)) as confirmedOrders,
                SUM(IF(status = 'pending', 1, 0)) as pendingRequests,
                SUM(IF(status IN ('processed', 'shipped'), 1, 0)) as inProgress,
                SUM(IF(status = 'delivered', 1, 0)) as deliveredOrders,
                SUM(IF(cancellation_request = TRUE, 1, 0)) as cancellationRequests,
                SUM(IF(refund_request = TRUE, 1, 0)) as refundRequests,
                SUM(IF(refund_status = 'processed', 1, 0)) as refundsProcessed
            FROM orders WHERE seller_id = %s;
        """
        cursor.execute(query, (seller_id,))
        stats = cursor.fetchone() or {}
        return jsonify({
            "totalRequests": stats.get('totalRequests', 0) or 0,
            "confirmedOrders": stats.get('confirmedOrders', 0) or 0,
            "pendingRequests": stats.get('pendingRequests', 0) or 0,
            "totalProcessed": (stats.get('inProgress', 0) or 0) + (stats.get('deliveredOrders', 0) or 0),
            "delivered": stats.get('deliveredOrders', 0) or 0,
            "pendingDelivery": stats.get('inProgress', 0) or 0,
            "cancellationRequests": stats.get('cancellationRequests', 0) or 0,
            "refundRequests": stats.get('refundRequests', 0) or 0,
            "refundsProcessed": stats.get('refundsProcessed', 0) or 0,
        })
    except Exception as e:
        current_app.logger.error(f"Error fetching seller order stats: {e}", exc_info=True)
        return jsonify({"error": str(e)}), 500
    finally:
        if cursor: cursor.close()


@seller_bp.route('/api/orders/table')
@seller_required
def get_seller_orders_table_api():
    """
    Fetches paginated order data.
    MODIFIED: Now also fetches the product_id and image_url for each item.
    """
    seller_id = session['user_id']
    table_type = request.args.get('type', 'new')
    
    where_clause = ""
    if table_type == 'new': where_clause = "AND o.status = 'pending'"
    elif table_type == 'progress': where_clause = "AND o.status IN ('processed', 'shipped', 'delivered')"
    elif table_type == 'cancellations': where_clause = "AND o.cancellation_request = TRUE"
    elif table_type == 'refunds': where_clause = "AND o.refund_request = TRUE"
    
    base_query = f"FROM orders o JOIN users buyer ON o.buyer_id = buyer.user_id WHERE o.seller_id = %s {where_clause}"
    params = (seller_id,)
    
    data_query = f"SELECT o.order_id, o.order_number, o.total_amount, o.status, o.shipping_address, DATE_FORMAT(o.created_at, '%Y-%m-%d') as order_date, buyer.full_name as buyer_name, o.cancellation_reason, o.refund_status {base_query} ORDER BY o.created_at DESC"
    count_query = f"SELECT COUNT(*) as total {base_query}"
    
    paginated_result = execute_paginated_query(data_query, params, count_query, params)

    db = get_db()
    cursor = db.cursor(dictionary=True)
    order_ids = [order['order_id'] for order in paginated_result['data']]

    if order_ids:
        placeholders = ', '.join(['%s'] * len(order_ids))
        # --- THIS QUERY IS NOW FIXED to include the product_id and image_url ---
        query_items = f"""
            SELECT 
                oi.order_id, 
                oi.quantity,
                p.product_id, 
                p.name as product_name,
                pi.image_url
            FROM order_items oi
            JOIN products p ON oi.product_id = p.product_id
            LEFT JOIN (
                SELECT product_id, image_url 
                FROM product_images WHERE is_primary = TRUE
            ) pi ON p.product_id = pi.product_id
            WHERE oi.order_id IN ({placeholders})
        """
        cursor.execute(query_items, tuple(order_ids))
        items_by_order_id = {}
        for item in cursor.fetchall():
            oid = item['order_id']
            if oid not in items_by_order_id:
                items_by_order_id[oid] = []
            items_by_order_id[oid].append(item)

        for order in paginated_result['data']:
            order['items'] = items_by_order_id.get(order['order_id'], [])
            
    cursor.close()
    return jsonify(paginated_result)

@seller_bp.route('/api/order/confirm', methods=['POST'])
@seller_required
def confirm_order_api():
    """
    Confirms a 'pending' order, changing its status to 'processed',
    REDUCING product stock, and sending a notification email to the buyer.
    """
    data = request.get_json()
    order_id = data.get('orderId')
    seller_id = session['user_id']

    if not order_id:
        return jsonify({"error": "Order ID is required."}), 400

    db = get_db()
    cursor = db.cursor(dictionary=True)
    try:
        # Step 1: Verify the order belongs to the seller and is 'pending'
        cursor.execute("""
            SELECT o.order_id, o.order_number, o.status, u.full_name as buyer_name, u.email as buyer_email
            FROM orders o JOIN users u ON o.buyer_id = u.user_id
            WHERE o.order_id = %s AND o.seller_id = %s
        """, (order_id, seller_id))
        order = cursor.fetchone()

        if not order or order['status'] != 'pending':
            return jsonify({"error": "Order not found, already confirmed, or you lack permission."}), 404

        # --- MODIFICATION: Reduce product stock ---
        # Step 2: Get all items from the order to update stock
        cursor.execute("SELECT product_id, quantity FROM order_items WHERE order_id = %s", (order_id,))
        items = cursor.fetchall()

        for item in items:
            # This query safely decrements the stock quantity
            cursor.execute(
                "UPDATE products SET stock_quantity = stock_quantity - %s WHERE product_id = %s",
                (item['quantity'], item['product_id'])
            )

        # Step 3: Update the order status to 'processed'
        cursor.execute(
            "UPDATE orders SET status = 'processed', processed_at = NOW() WHERE order_id = %s",
            (order_id,)
        )
        db.commit()

        # Step 4: Send notification email to the buyer
        try:
            order['status'] = 'processed' # Manually update status for the template
            html_body = render_template('emails/order_status_update.html',
                                        buyer_name=order['buyer_name'],
                                        order=order)
            send_email(
                recipient=order['buyer_email'],
                subject=f"Your Gadgetmart Order #{order['order_number']} is Confirmed!",
                body="Your order has been confirmed by the seller and is being processed.",
                html=html_body
            )
        except Exception as e:
            current_app.logger.error(f"Failed to send order confirmation email: {e}")

        return jsonify({"success": True, "message": "Order confirmed, stock updated, and notification sent."})

    except Exception as e:
        db.rollback()
        current_app.logger.error(f"Error confirming order: {e}", exc_info=True)
        return jsonify({"error": "Database error."}), 500
    finally:
        if cursor: cursor.close()


@seller_bp.route('/api/order/update_delivery', methods=['POST'])
@seller_required
def update_delivery_status_api():
    """Updates the delivery status of an order and notifies the buyer."""
    data = request.get_json()
    order_id = data.get('orderId')
    new_status = data.get('status')
    seller_id = session['user_id']
    
    if new_status not in ['shipped', 'delivered']:
        return jsonify({"error": "Invalid status for delivery update."}), 400

    db = get_db()
    cursor = db.cursor(dictionary=True)
    try:
        # Get order and buyer info for the email
        cursor.execute("""
            SELECT o.order_id, o.order_number, u.full_name as buyer_name, u.email as buyer_email
            FROM orders o JOIN users u ON o.buyer_id = u.user_id
            WHERE o.order_id = %s AND o.seller_id = %s
        """, (order_id, seller_id))
        order = cursor.fetchone()

        if not order:
             return jsonify({"error": "Order not found or you do not have permission."}), 404

        # Update the order status
        cursor.execute("UPDATE orders SET status = %s WHERE order_id = %s", (new_status, order_id))
        db.commit()

        # Send notification email
        try:
            order['status'] = new_status # Update status for the template
            subject = f"Your Order #{order['order_number']} has been {new_status.title()}!"
            html_body = render_template('emails/order_status_update.html',
                                        buyer_name=order['buyer_name'],
                                        order=order)
            send_email(
                recipient=order['buyer_email'],
                subject=subject,
                body=f"Your order status has been updated to: {new_status}",
                html=html_body
            )
        except Exception as e:
            current_app.logger.error(f"Failed to send delivery status email: {e}")

        return jsonify({"success": True, "message": f"Order status updated to {new_status}."})
    except Exception as e:
        db.rollback()
        current_app.logger.error(f"Error updating delivery status: {e}", exc_info=True)
        return jsonify({"error": "Database error."}), 500
    finally:
        if cursor: cursor.close()

@seller_bp.route('/api/order/handle_cancellation', methods=['POST'])
@seller_required
def handle_cancellation_api():
    """Approves or rejects a buyer's cancellation request."""
    data = request.get_json(); order_id = data.get('orderId'); approved = data.get('approved'); reason = data.get('reason', ''); seller_id = session['user_id']
    db = get_db()
    cursor = db.cursor()
    try:
        if approved:
            cursor.execute("UPDATE orders SET status = 'cancelled', refund_request = TRUE, cancellation_request = FALSE WHERE order_id = %s AND seller_id = %s", (order_id, seller_id))
            items_cursor = db.cursor(dictionary=True)
            items_cursor.execute("SELECT product_id, quantity FROM order_items WHERE order_id = %s", (order_id,))
            for item in items_cursor.fetchall():
                cursor.execute("UPDATE products SET stock_quantity = stock_quantity + %s WHERE product_id = %s", (item['quantity'], item['product_id']))
            items_cursor.close()
            message = "Cancellation approved. Order is now pending refund."
        else:
            cursor.execute("UPDATE orders SET cancellation_request = FALSE, cancellation_reason = %s WHERE order_id = %s AND seller_id = %s", (reason, order_id, seller_id))
            message = "Cancellation request rejected."
        db.commit()
        return jsonify({"success": True, "message": message})
    finally:
        if cursor: cursor.close()


@seller_bp.route('/api/update_product_status', methods=['POST'])
@seller_required
def update_seller_product_status():
    """
    Activates or deactivates a product owned by the seller.
    Prevents seller from reactivating a product deactivated by an admin.
    """
    cursor = None
    db = get_db()
    try:
        data = request.get_json()
        product_id = data.get('productId')
        # Ensure new_status is correctly cast to a boolean, but store as 0 or 1
        new_status = bool(data.get('isActive'))
        seller_id = session['user_id']
        
        cursor = db.cursor(dictionary=True)

        # First, fetch the product and its current status
        # This assumes you have an `last_deactivated_by` column in your `products` table
        cursor.execute("SELECT is_active, last_deactivated_by, seller_id FROM products WHERE product_id = %s", (product_id,))
        product = cursor.fetchone()

        if not product or product['seller_id'] != seller_id:
            return jsonify({"error": "Product not found or you do not have permission."}), 404

        # Block seller from reactivating if the product was admin-deactivated
        if new_status and product['last_deactivated_by'] == 'admin':
            return jsonify({"error": "This product's status was set by an admin and cannot be changed by you."}), 403

        # Determine the value for `last_deactivated_by`
        # It's 'seller' if the seller is deactivating, otherwise it's NULL
        deactivated_by = 'seller' if not new_status else None
        
        # Update the product's active status and the `last_deactivated_by` flag
        update_cursor = db.cursor()
        update_cursor.execute("UPDATE products SET is_active = %s, last_deactivated_by = %s WHERE product_id = %s AND seller_id = %s", (new_status, deactivated_by, product_id, seller_id))
        
        if update_cursor.rowcount == 0:
            return jsonify({"error": "Product not found or update failed."}), 404

        db.commit()
        return jsonify({"message": "Product status updated successfully."}), 200
    except Exception as e:
        if db: db.rollback()
        current_app.logger.error(f"Error updating product status: {e}", exc_info=True)
        return jsonify({"error": "An internal server error occurred."}), 500
    finally:
        if cursor: cursor.close()


@seller_bp.route('/api/update_product_stock', methods=['POST'])
@seller_required
def update_seller_product_stock():
    """Updates the stock quantity for a product owned by the seller."""
    cursor = None
    db = get_db()
    try:
        data = request.get_json(); product_id = data.get('productId'); new_stock = int(data.get('newStock')); seller_id = session['user_id']
        if new_stock < 0: return jsonify({"error": "Stock cannot be negative."}), 400
        cursor = db.cursor()
        cursor.execute("UPDATE products SET stock_quantity = %s WHERE product_id = %s AND seller_id = %s", (new_stock, product_id, seller_id))
        if cursor.rowcount == 0: return jsonify({"error": "Product not found or you do not have permission."}), 404
        db.commit()
        return jsonify({"message": f"Stock updated to {new_stock}."}), 200
    except Exception as e:
        if db: db.rollback()
        current_app.logger.error(f"Error updating product stock: {e}", exc_info=True)
        return jsonify({"error": "An internal server error occurred."}), 500
    finally:
        if cursor: cursor.close()


@seller_bp.route('/api/delete_product', methods=['POST'])
@seller_required
def delete_seller_product():
    """Deletes a product owned by the seller."""
    cursor = None
    db = get_db()
    try:
        data = request.get_json(); product_id = data.get('productId'); seller_id = session['user_id']
        cursor = db.cursor()
        cursor.execute("DELETE FROM products WHERE product_id = %s AND seller_id = %s", (product_id, seller_id))
        if cursor.rowcount == 0: return jsonify({"error": "Product not found or you do not have permission."}), 404
        db.commit()
        return jsonify({"message": "Product deleted successfully."}), 200
    except Exception as e:
        if db: db.rollback()
        current_app.logger.error(f"Error deleting product: {e}", exc_info=True)
        if '1451' in str(e): return jsonify({"error": "Cannot delete product because it is part of existing orders."}), 409
        return jsonify({"error": "An internal server error occurred."}), 500
    finally:
        if cursor: cursor.close()


@seller_bp.route('/api/revenue_chart')
@seller_required
def get_revenue_chart_data():
    """API for the Revenue Trend chart."""
    cursor = None
    try:
        seller_id = session['user_id']; period = request.args.get('period', 'month'); db = get_db(); cursor = db.cursor(dictionary=True)
        time_filter = get_time_filter_sql(period, 'created_at'); group_by_logic = "DATE(created_at)"
        if period == 'day': group_by_logic = "HOUR(created_at)"
        elif period == 'year': group_by_logic = "MONTHNAME(created_at)"
        query = f"SELECT {group_by_logic} as label, SUM(total_amount) as value FROM orders WHERE seller_id = %s AND status = 'delivered' AND {time_filter} GROUP BY label ORDER BY MIN(created_at) ASC;"
        cursor.execute(query, (seller_id,))
        data = cursor.fetchall()
        labels = [row['label'] for row in data]
        values = [float(row['value']) for row in data]
        return jsonify({"labels": labels, "values": values})
    except Exception as e:
        current_app.logger.error(f"Error fetching revenue chart: {e}", exc_info=True)
        return jsonify({"labels": [], "values": []}), 500
    finally:
        if cursor: cursor.close()


@seller_bp.route('/api/orders_chart')
@seller_required
def get_orders_chart_data():
    """API for the Orders Received chart."""
    cursor = None
    try:
        seller_id = session['user_id']; period = request.args.get('period', 'month'); db = get_db(); cursor = db.cursor(dictionary=True)
        time_filter = get_time_filter_sql(period, 'created_at'); group_by_logic = "DATE(created_at)"
        if period == 'day': group_by_logic = "HOUR(created_at)"
        elif period == 'year': group_by_logic = "MONTHNAME(created_at)"
        query = f"SELECT {group_by_logic} as label, COUNT(order_id) as value FROM orders WHERE seller_id = %s AND {time_filter} GROUP BY label ORDER BY MIN(created_at) ASC;"
        cursor.execute(query, (seller_id,))
        data = cursor.fetchall()
        labels = [row['label'] for row in data]
        values = [int(row['value']) for row in data]
        return jsonify({"labels": labels, "values": values})
    except Exception as e:
        current_app.logger.error(f"Error fetching orders chart: {e}", exc_info=True)
        return jsonify({"labels": [], "values": []}), 500
    finally:
        if cursor: cursor.close()


@seller_bp.route('/api/categories')
@seller_required
def get_categories_for_seller():
    """Fetches all parent categories for form dropdowns."""
    cursor = None
    try:
        db = get_db(); cursor = db.cursor(dictionary=True)
        cursor.execute("SELECT category_id, name FROM categories ORDER BY name ASC")
        return jsonify(cursor.fetchall())
    except Exception as e:
        current_app.logger.error(f"Error fetching categories: {e}", exc_info=True)
        return jsonify({"error": "Could not load categories"}), 500
    finally:
        if cursor: cursor.close()


@seller_bp.route('/api/categories/<int:category_id>/subcategories')
@seller_required
def get_subcategories_for_seller(category_id):
    """Fetches subcategories for a given parent category."""
    cursor = None
    try:
        db = get_db(); cursor = db.cursor(dictionary=True)
        cursor.execute("SELECT subcategory_id, name FROM subcategories WHERE category_id = %s ORDER BY name ASC", (category_id,))
        return jsonify(cursor.fetchall())
    except Exception as e:
        current_app.logger.error(f"Error fetching subcategories: {e}", exc_info=True)
        return jsonify({"error": "Could not load subcategories"}), 500
    finally:
        if cursor: cursor.close()


@seller_bp.route('/product/<int:product_id>')
@seller_required
def seller_product_detail(product_id):
    """
    Renders the detailed view of a single product for the seller,
    ensuring the product belongs to them.
    """
    seller_id = session['user_id']
    db = get_db()
    cursor = db.cursor(dictionary=True)
    try:
        # Security Check: Fetch the product ONLY if it belongs to the logged-in seller
        cursor.execute("SELECT * FROM products WHERE product_id = %s AND seller_id = %s", (product_id, seller_id))
        product = cursor.fetchone()
        
        if not product:
            flash('Product not found or you do not have permission to view it.', 'danger')
            return redirect(url_for('seller.seller_products'))

        # Fetch all images for this product
        cursor.execute("SELECT image_url, is_primary FROM product_images WHERE product_id = %s ORDER BY is_primary DESC, display_order ASC", (product_id,))
        images = cursor.fetchall()
        
        # Fetch all specifications for this product
        cursor.execute("SELECT spec_key, spec_value FROM product_specifications WHERE product_id = %s ORDER BY display_order ASC", (product_id,))
        specifications = cursor.fetchall()
        
        return render_template('seller/product_detail.html', product=product, images=images, specifications=specifications)
    except Exception as e:
        current_app.logger.error(f"Error fetching product detail for seller {seller_id}, product {product_id}: {e}", exc_info=True)
        flash("Could not retrieve the product details.", "danger")
        return redirect(url_for('seller.seller_products'))
    finally:
        if cursor: cursor.close()

@seller_bp.route('/api/process_order', methods=['POST'])
def process_order_api():
    seller_id = session.get('user_id')
    data = request.get_json() or {}
    order_id = data.get('order_id')

    if not order_id:
        return jsonify({"error": "Order ID is required."}), 400

    db = get_db()
    cursor = db.cursor(dictionary=True)

    try:
        # Check if the order belongs to the seller and is pending
        cursor.execute("SELECT status FROM orders WHERE order_id = %s AND seller_id = %s", (order_id, seller_id))
        order = cursor.fetchone()
        if not order or order['status'] != 'pending':
            return jsonify({"error": "Order not found or cannot be processed."}), 400

        # --- NEW LOGIC: Reduce product stock
        cursor.execute("SELECT product_id, quantity FROM order_items WHERE order_id = %s", (order_id,))
        items = cursor.fetchall()

        for item in items:
            cursor.execute(
                "UPDATE products SET stock_quantity = stock_quantity - %s WHERE product_id = %s",
                (item['quantity'], item['product_id'])
            )

        # Update the order status to 'processed'
        cursor.execute(
            "UPDATE orders SET status = 'processed', processed_at = NOW() WHERE order_id = %s",
            (order_id,)
        )
        db.commit()

        return jsonify({"success": True, "message": "Order confirmed and stock updated."}), 200

    except Exception as e:
        db.rollback()
        return jsonify({"error": str(e)}), 500
    finally:
        cursor.close()


@seller_bp.route('/api/order/process_refund', methods=['POST'])
@seller_required
def process_refund_api():
    """
    Processes a refund request, updating the order's refund status and restoring stock.
    This should be called after a seller approves a refund request.
    """
    data = request.get_json()
    order_id = data.get('orderId')
    seller_id = session['user_id']
    
    if not order_id:
        return jsonify({"error": "Order ID is required."}), 400

    db = get_db()
    cursor = db.cursor(dictionary=True)
    try:
        # First, ensure the order is in a state that can be refunded (e.g., delivered and refund requested)
        cursor.execute("""
            SELECT o.order_id, o.refund_request, u.email AS buyer_email, u.full_name AS buyer_name, o.order_number, o.total_amount
            FROM orders o JOIN users u ON o.buyer_id = u.user_id
            WHERE o.order_id = %s AND o.seller_id = %s
        """, (order_id, seller_id))
        order = cursor.fetchone()

        if not order or not order['refund_request']:
            return jsonify({"error": "This order is not eligible for a refund at this time."}), 400

        # --- MODIFICATION: Restore product stock ---
        # Get all items from the order
        cursor.execute("SELECT product_id, quantity FROM order_items WHERE order_id = %s", (order_id,))
        items = cursor.fetchall()
        for item in items:
            cursor.execute(
                "UPDATE products SET stock_quantity = stock_quantity + %s WHERE product_id = %s",
                (item['quantity'], item['product_id'])
            )
        
        # Update the order to reflect that the refund has been processed
        cursor.execute("""
            UPDATE orders SET refund_status = 'processed', refund_request = FALSE 
            WHERE order_id = %s
        """, (order_id,))
        
        db.commit()

        # --- Send Notification Email ---
        try:
            html_body = render_template('emails/refund_status.html',
                                        buyer_name=order['buyer_name'],
                                        order_number=order['order_number'],
                                        order_id=order_id,
                                        refund_amount=order['total_amount'],
                                        status='processed',
                                        reason=None)
            send_email(
                recipient=order['buyer_email'],
                subject=f"Your Refund for Order #{order['order_number']} has been Processed",
                body="Your refund has been processed successfully.",
                html=html_body
            )
        except Exception as e:
            current_app.logger.error(f"Failed to send refund processed email: {e}")

        return jsonify({"success": True, "message": "Refund processed and stock restored."})

    except Exception as e:
        db.rollback()
        current_app.logger.error(f"Error processing refund: {e}", exc_info=True)
        return jsonify({"error": "An internal server error occurred."}), 500
    finally:
        if cursor: cursor.close()