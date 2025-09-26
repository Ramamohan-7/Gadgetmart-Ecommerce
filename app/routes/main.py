from flask import Blueprint, render_template, session, flash, request, redirect, url_for,jsonify, current_app
from app.db import get_db, execute_paginated_query

main_bp = Blueprint('main', __name__)

@main_bp.route('/')
def homepage():
    """
    Homepage: fetch recent approved products (with primary image if available),
    categories list, and cart_count for logged-in buyers.
    """
    db = get_db()
    cursor = db.cursor(dictionary=True)

    # Use same query as before (approved products + primary image)
    query = """
        SELECT p.*, pi.image_url
        FROM products p
        LEFT JOIN (
            SELECT product_id, image_url
            FROM product_images
            WHERE is_primary = TRUE
        ) AS pi ON p.product_id = pi.product_id
        WHERE p.approval_status = 'approved'
        ORDER BY p.created_at DESC
        LIMIT 8
    """
    cursor.execute(query)
    recent_products = cursor.fetchall()

    cart_count = 0
    wishlist_count = 0 # Initialize wishlist count
    if 'loggedin' in session and session.get('role') == 'buyer':
        buyer_id = session['user_id']
        # Get cart count
        cursor.execute("SELECT SUM(quantity) as count FROM cart WHERE buyer_id = %s", (buyer_id,))
        cart_result = cursor.fetchone()
        if cart_result and cart_result.get('count'):
            cart_count = cart_result['count']
        
        # THIS IS THE NEW PART: Get wishlist count
        cursor.execute("SELECT COUNT(wishlist_id) as count FROM wishlist WHERE buyer_id = %s", (buyer_id,))
        wishlist_result = cursor.fetchone()
        if wishlist_result and wishlist_result.get('count'):
            wishlist_count = wishlist_result['count']

    # categories can be passed from DB or hard-coded; keep simple list for template
    main_categories = [
        {'id': 1, 'name': 'Smartphones & Accessories', 'icon': 'bi bi-phone'},
        {'id': 2, 'name': 'Computers & Laptops', 'icon': 'bi bi-laptop'},
        {'id': 3, 'name': 'TV & Home Entertainment', 'icon': 'bi bi-tv'},
        {'id': 4, 'name': 'Audio & Headphones', 'icon': 'bi bi-headphones'},
        {'id': 5, 'name': 'Cameras & Photography', 'icon': 'bi bi-camera'},
        {'id': 6, 'name': 'Wearable Technology', 'icon': 'bi bi-smartwatch'},
        {'id': 7, 'name': 'Gaming', 'icon': 'bi bi-controller'},
        {'id': 8, 'name': 'Smart Home', 'icon': 'bi bi-house-door'}
    ]

    return render_template('index.html', recent_products=recent_products, cart_count=cart_count,wishlist_count=wishlist_count, categories=main_categories)


@main_bp.route('/search')
def search_page():
    db = get_db()
    cursor = db.cursor(dictionary=True)
    try:
        cursor.execute("""
            SELECT c.category_id, c.name, COUNT(p.product_id) as product_count
            FROM categories c
            JOIN products p ON c.category_id = p.category_id
            WHERE p.approval_status = 'approved' AND p.is_active = TRUE
            GROUP BY c.category_id, c.name
            HAVING product_count > 0
            ORDER BY c.name ASC;
        """)
        categories = cursor.fetchall()

        cursor.execute("SELECT CEIL(MAX(price)) as max_price FROM products WHERE approval_status='approved' AND is_active=TRUE")
        max_price_result = cursor.fetchone()
        max_price = max_price_result['max_price'] if max_price_result and max_price_result['max_price'] else 50000

        # # Fetch brands
        # cursor.execute("SELECT DISTINCT brand as name FROM products WHERE brand IS NOT NULL AND brand <> '' ORDER BY brand ASC")
        # brands = cursor.fetchall()

        return render_template('search.html', categories=categories, max_price=max_price)
    finally:
        cursor.close()

@main_bp.route('/api/search')
def search_api():
    """
    API endpoint that performs the actual search and filtering of products.
    This version contains the corrected SQL query logic.
    """
    db = get_db()
    cursor = db.cursor(dictionary=True)
    try:
        # --- GATHER ALL FILTER PARAMETERS (Unchanged) ---
        search_query = request.args.get('q', '')
        category_ids = request.args.getlist('category')
        brand_filters = request.args.getlist('brand')
        rating = request.args.get('rating', type=int)
        availability = request.args.get('availability')
        min_price = request.args.get('min_price', type=float, default=0)
        max_price = request.args.get('max_price', type=float)
        sort_by = request.args.get('sort', 'newest')

        # --- THIS IS THE PRIMARY FIX: Corrected Query Construction ---
        
        # Start with a base that includes all necessary joins
        base_query = """
            FROM products p
            LEFT JOIN (
                SELECT product_id, image_url FROM product_images WHERE is_primary=TRUE
            ) pi ON p.product_id = pi.product_id
            JOIN subcategories sc ON p.subcategory_id = sc.subcategory_id
        """
        
        conditions = ["p.approval_status = 'approved'", "p.is_active = TRUE"]
        params = []

        if search_query:
            conditions.append("(p.name LIKE %s OR p.description LIKE %s)")
            params.extend([f"%{search_query}%", f"%{search_query}%"])
        
        if category_ids:
            # The JOIN with subcategories allows us to filter on the parent category_id
            placeholders = ', '.join(['%s'] * len(category_ids))
            conditions.append(f"sc.category_id IN ({placeholders})")
            params.extend(category_ids)
            
        if brand_filters:
            placeholders = ', '.join(['%s'] * len(brand_filters))
            conditions.append(f"p.brand IN ({placeholders})")
            params.extend(brand_filters)
            
        if rating:
            conditions.append("p.rating >= %s")
            params.append(rating)
            
        if availability == "in_stock":
            # Corrected column name from 'stock' to 'stock_quantity'
            conditions.append("p.stock_quantity > 0")
            
        if min_price is not None:
            conditions.append("p.price >= %s")
            params.append(min_price)
            
        if max_price is not None:
            conditions.append("p.price <= %s")
            params.append(max_price)

        # Build final clauses
        where_clause = " WHERE " + " AND ".join(conditions) if conditions else ""
        order_clause = "ORDER BY p.created_at DESC"
        if sort_by == 'price_asc': order_clause = "ORDER BY p.price ASC"
        elif sort_by == 'price_desc': order_clause = "ORDER BY p.price DESC"

        # --- Execute the Queries ---
        
        count_query = f"SELECT COUNT(DISTINCT p.product_id) as total {base_query} {where_clause}"
        data_query = f"SELECT DISTINCT p.product_id, p.name, p.price, pi.image_url {base_query} {where_clause} {order_clause}"

        paginated_result = execute_paginated_query(data_query, tuple(params), count_query, tuple(params))

        # "Similar products" logic remains the same but will now trigger correctly
        if paginated_result["pagination"]["total_records"] == 0 and search_query:
            cursor.execute("""
                SELECT DISTINCT p.product_id, p.name, p.price, pi.image_url
                FROM products p
                LEFT JOIN (
                    SELECT product_id, image_url FROM product_images WHERE is_primary=TRUE
                ) pi ON p.product_id = pi.product_id
                WHERE p.approval_status='approved' AND p.is_active=TRUE
                AND (SOUNDEX(p.name)=SOUNDEX(%s) OR p.name LIKE %s)
                LIMIT 10
            """, (search_query, f"%{search_query[0:4]}%")) # Make the LIKE search broader
            similar = cursor.fetchall()
            return jsonify({
                "data": similar,
                "pagination": {"current_page": 1, "total_pages": 1, "total_records": len(similar)},
                "similar": True
            })

        return jsonify(paginated_result)

    except Exception as e:
        current_app.logger.error(f"Search API error: {e}", exc_info=True)
        return jsonify({"data":[],"pagination":{"current_page":1,"total_pages":1,"total_records":0},"error":"An error occurred"}),500
    finally:
        if cursor: cursor.close()

@main_bp.route('/products')
def all_products_page():
    """
    Renders the main product listing page and fetches all necessary data for the filter sidebar.
    """
    db = get_db()
    cursor = db.cursor(dictionary=True)
    try:
        # Fetch categories and their subcategories with product counts
        cursor.execute("""
            SELECT c.category_id, c.name as category_name, sc.subcategory_id, sc.name as subcategory_name
            FROM categories c
            JOIN subcategories sc ON c.category_id = sc.category_id
            JOIN products p ON sc.subcategory_id = p.subcategory_id
            WHERE p.approval_status = 'approved' AND p.is_active = TRUE
            GROUP BY c.category_id, c.name, sc.subcategory_id, sc.name
            ORDER BY c.name ASC, sc.name ASC;
        """)
        filter_data_raw = cursor.fetchall()

        # Process into a nested structure for the template
        categories = []
        temp_cats = {}
        for row in filter_data_raw:
            cat_id = row['category_id']
            if cat_id not in temp_cats:
                temp_cats[cat_id] = {"category_id": cat_id, "name": row['category_name'], "subcategories": []}
            temp_cats[cat_id]['subcategories'].append({"subcategory_id": row['subcategory_id'], "name": row['subcategory_name']})
        categories = list(temp_cats.values())
        
        # Fetch all unique brands with product counts
        cursor.execute("""
            SELECT brand, COUNT(product_id) as product_count FROM products
            WHERE approval_status = 'approved' AND is_active = TRUE AND brand IS NOT NULL AND brand != ''
            GROUP BY brand ORDER BY brand ASC;
        """)
        brands = cursor.fetchall()
        
        # Fetch max price for the slider
        cursor.execute("SELECT CEIL(MAX(price)) as max_price FROM products WHERE approval_status = 'approved' AND is_active = TRUE")
        max_price = (cursor.fetchone() or {}).get('max_price') or 50000

        return render_template('all_products.html', categories=categories, brands=brands, max_price=max_price)
    finally:
        if cursor: cursor.close()

@main_bp.route('/category/<int:category_id>')
@main_bp.route('/category/<int:category_id>/<int:subcategory_id>')
def category_products_page(category_id, subcategory_id=None):
    """
    Renders the main product listing page for a given category or subcategory.
    It fetches the necessary filter data to build the sidebar.
    """
    db = get_db()
    cursor = db.cursor(dictionary=True)
    try:
        # Fetch the main category's name for the page title
        cursor.execute("SELECT name FROM categories WHERE category_id = %s", (category_id,))
        category = cursor.fetchone()
        if not category:
            flash("Category not found.", "danger")
            return redirect(url_for('auth.homepage'))

        # Fetch all subcategories within this main category for the filter sidebar
        cursor.execute("""
            SELECT sc.subcategory_id, sc.name, COUNT(p.product_id) as product_count
            FROM subcategories sc
            JOIN products p ON sc.subcategory_id = p.subcategory_id
            WHERE sc.category_id = %s AND p.approval_status = 'approved' AND p.is_active = TRUE
            GROUP BY sc.subcategory_id, sc.name
            HAVING product_count > 0
            ORDER BY sc.name ASC;
        """, (category_id,))
        subcategories = cursor.fetchall()
        
        # Fetch the max price within this category for the price slider
        cursor.execute("""
            SELECT CEIL(MAX(price)) as max_price FROM products 
            WHERE category_id = %s AND approval_status = 'approved' AND is_active = TRUE
        """, (category_id,))
        max_price_result = cursor.fetchone()
        max_price = max_price_result['max_price'] if max_price_result and max_price_result['max_price'] else 50000

        return render_template(
            'all_products.html', 
            category=category,
            subcategories=subcategories,
            max_price=max_price,
            # Pass the initial subcategory ID to the template if it was in the URL
            initial_subcategory_id=subcategory_id
        )
    finally:
        if cursor: cursor.close()

@main_bp.route('/api/category_products')
def category_products_api():
    """
    API endpoint that performs the actual filtering and sorting of products
    for a specific category page.
    """
    db = get_db()
    cursor = db.cursor(dictionary=True)
    try:
        # --- GATHER ALL FILTER PARAMETERS ---
        category_id = request.args.get('category_id', type=int)
        subcategory_ids = request.args.getlist('subcategory')
        min_price = request.args.get('min_price', type=float, default=0)
        max_price = request.args.get('max_price', type=float)
        sort_by = request.args.get('sort', 'newest')

        if not category_id:
            return jsonify({"error": "Category ID is required."}), 400

        # --- BUILD THE SQL QUERY DYNAMICALLY ---
        conditions = ["p.approval_status = 'approved'", "p.is_active = TRUE", "p.category_id = %s"]
        params = [category_id]

        if subcategory_ids:
            sc_placeholders = ', '.join(['%s'] * len(subcategory_ids))
            conditions.append(f"p.subcategory_id IN ({sc_placeholders})")
            params.extend(subcategory_ids)

        if min_price is not None: conditions.append("p.price >= %s"); params.append(min_price)
        if max_price is not None: conditions.append("p.price <= %s"); params.append(max_price)
            
        order_clause = "ORDER BY p.created_at DESC" # Default
        if sort_by == 'price_asc': order_clause = "ORDER BY p.price ASC"
        elif sort_by == 'price_desc': order_clause = "ORDER BY p.price DESC"
            
        where_clause = " WHERE " + " AND ".join(conditions)
        
        base_query = f"""
            FROM products p
            LEFT JOIN (
                SELECT product_id, image_url FROM product_images WHERE is_primary = TRUE
            ) pi ON p.product_id = pi.product_id
            {where_clause}
        """
        
        count_query = f"SELECT COUNT(DISTINCT p.product_id) as total {base_query}"
        data_query = f"SELECT DISTINCT p.product_id, p.name, p.price, pi.image_url {base_query} {order_clause}"
        
        paginated_result = execute_paginated_query(data_query, tuple(params), count_query, tuple(params))
        return jsonify(paginated_result)

    except Exception as e:
        current_app.logger.error(f"Error in category products API: {e}", exc_info=True)
        return jsonify({"error": "An error occurred during search."}), 500
    finally:
        if cursor: cursor.close()
        
@main_bp.route('/api/products')
def all_products_api():
    """
    API endpoint that performs the actual filtering and sorting of all products.
    This version fixes the DISTINCT vs ORDER BY SQL error.
    """
    try:
        db = get_db()
        
        # --- GATHER ALL FILTER PARAMETERS (Unchanged) ---
        category_ids = request.args.getlist('category')
        subcategory_ids = request.args.getlist('subcategory')
        brands = request.args.getlist('brand')
        min_price = request.args.get('min_price', type=float)
        max_price = request.args.get('max_price', type=float)
        rating = request.args.get('rating', type=int)
        sort_by = request.args.get('sort', 'newest')

        # --- BUILD THE SQL QUERY SAFELY (Unchanged) ---
        conditions = ["p.approval_status = 'approved'", "p.is_active = TRUE"]
        params = []
        if category_ids:
            conditions.append(f"p.category_id IN ({', '.join(['%s'] * len(category_ids))})")
            params.extend(category_ids)
        if subcategory_ids:
            conditions.append(f"p.subcategory_id IN ({', '.join(['%s'] * len(subcategory_ids))})")
            params.extend(subcategory_ids)
        if brands:
            conditions.append(f"p.brand IN ({', '.join(['%s'] * len(brands))})")
            params.extend(brands)
        if rating:
            conditions.append("p.rating >= %s")
            params.append(rating)
        if min_price is not None:
            conditions.append("p.price >= %s")
            params.append(min_price)
        if max_price is not None:
            conditions.append("p.price <= %s")
            params.append(max_price)
            
        # --- THIS IS THE PRIMARY FIX: Adjust ORDER BY and SELECT clauses ---
        
        order_clause = "ORDER BY p.created_at DESC" # Default
        extra_select_columns = ", p.created_at" # Default extra column for sorting
        
        if sort_by == 'price_asc':
            order_clause = "ORDER BY p.price ASC"
            extra_select_columns = ", p.price" # price is already in the SELECT list
        elif sort_by == 'price_desc':
            order_clause = "ORDER BY p.price DESC"
            extra_select_columns = ", p.price" # price is already in the SELECT list
        elif sort_by == 'rating':
            order_clause = "ORDER BY p.rating DESC"
            extra_select_columns = ", p.rating" # Add rating to the SELECT list for sorting
            
        where_clause = " WHERE " + " AND ".join(conditions)
        
        base_query = f"""
            FROM products p
            LEFT JOIN (SELECT product_id, image_url FROM product_images WHERE is_primary = TRUE) pi ON p.product_id = pi.product_id
            {where_clause}
        """
        
        count_query = f"SELECT COUNT(DISTINCT p.product_id) as total {base_query}"
        
        # The data query now includes the extra column needed for the specific sort order
        data_query = f"SELECT DISTINCT p.product_id, p.name, p.price, pi.image_url {extra_select_columns} {base_query} {order_clause}"
        # --- END OF PRIMARY FIX ---
        
        paginated_result = execute_paginated_query(data_query, tuple(params), count_query, tuple(params))
        
        return jsonify(paginated_result)

    except Exception as e:
        current_app.logger.error(f"FATAL ERROR in all products API: {e}", exc_info=True)
        return jsonify({
            "error": "An error occurred while filtering products.",
            "data": [],
            "pagination": {"current_page": 1, "total_pages": 1, "total_records": 0}
        }), 500
    
@main_bp.route('/product/<int:product_id>')
def product_detail_page(product_id):
    """
    Renders the detailed view of a single product for any user.
    """
    db = get_db()
    cursor = db.cursor(dictionary=True)
    try:
        # Fetch the core product details, joining to get seller and category names
        cursor.execute("""
            SELECT p.*, u.full_name as seller_name, c.name as category_name, sc.name as subcategory_name
            FROM products p
            JOIN users u ON p.seller_id = u.user_id
            JOIN subcategories sc ON p.subcategory_id = sc.subcategory_id
            JOIN categories c ON p.category_id = c.category_id
            WHERE p.product_id = %s AND p.approval_status = 'approved' AND p.is_active = TRUE
        """, (product_id,))
        product = cursor.fetchone()
        
        # If product not found or not approved, redirect to a safe page
        if not product:
            flash('Product not found or is currently unavailable.', 'warning')
            return redirect(url_for('main.all_products_page'))

        # Fetch all images for this product, primary first
        cursor.execute("""
            SELECT image_url, is_primary FROM product_images 
            WHERE product_id = %s ORDER BY is_primary DESC, display_order ASC
        """, (product_id,))
        images = cursor.fetchall()
        
        # Fetch all specifications for this product
        cursor.execute("""
            SELECT spec_key, spec_value FROM product_specifications 
            WHERE product_id = %s ORDER BY display_order ASC
        """, (product_id,))
        specifications = cursor.fetchall()
        
        # Pass all data to a new, shared template
        return render_template('shared/product_detail.html', product=product, images=images, specifications=specifications)
    except Exception as e:
        current_app.logger.error(f"Error fetching product detail for product {product_id}: {e}", exc_info=True)
        flash("Could not retrieve the product details.", "danger")
        return redirect(url_for('main.all_products_page'))
    finally:
        if cursor: cursor.close()