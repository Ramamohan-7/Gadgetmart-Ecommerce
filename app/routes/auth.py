# /app/routes/auth.py
from flask import (
    Blueprint, render_template, request, redirect, url_for, flash, session,
    jsonify, current_app
)
from passlib.hash import pbkdf2_sha256 as sha256
from app.db import get_db,execute_paginated_query
import mysql.connector
import random
import string
import os
import requests
from urllib.parse import urlparse, urljoin
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired
from werkzeug.utils import secure_filename
from werkzeug.security import generate_password_hash, check_password_hash
from dotenv import load_dotenv
import time
from functools import wraps
from app.utils.uploads import save_image
from ..utils.helpers import is_safe_redirect_url



# load .env
load_dotenv()

# Optional Flask-Mail import (app may expose `mail` object)
try:
    from flask_mail import Message
    from app import mail
except Exception:
    mail = None

# Optional upload helper
try:
    from app.utils.uploads import save_image
except Exception:
    save_image = None

auth_bp = Blueprint('auth', __name__, url_prefix='/')

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        # Check if 'user_id' is stored in the session
        if 'user_id' not in session:
            # If not logged in, flash a message and redirect to the login page
            flash('Please log in to access this page.', 'warning')
            return redirect(url_for('auth.login', next=request.url))
        # If logged in, proceed to the original route function (e.g., profile())
        return f(*args, **kwargs)
    return decorated_function

# --- Config from .env (with safe defaults) ---
SECRET_KEY = os.getenv('SECRET_KEY', 'dev_secret_here')
serializer = URLSafeTimedSerializer(SECRET_KEY)

API_BASE = os.getenv('API_BASE_URL', '').rstrip('/')    
API_KEY = os.getenv('API_KEY', '')

COUNTRY_API_BASE_URL = os.getenv('API_BASE_URL')
COUNTRY_API_KEY = os.getenv('API_KEY')

# OTP lifetime (seconds)
OTP_TTL = int(os.getenv('OTP_TTL_SECONDS', 600))  # default 10 minutes

# --- Helpers ---------------------------------------------------------------

def generate_captcha(length=6):
    """Return a simple alphanumeric captcha string."""
    return ''.join(random.choices(string.ascii_uppercase + string.digits, k=length))

def generate_otp(length=6):
    """Generate numeric OTP as string."""
    return ''.join(random.choices(string.digits, k=length))

def is_safe_redirect_url(target):
    host_url = urlparse(request.host_url)
    redirect_url = urlparse(urljoin(request.host_url, target))
    return (
        redirect_url.scheme in ("http", "https")
        and host_url.netloc == redirect_url.netloc
    )


def send_email(recipient, subject, body, html=None):
    """
    Send email using Flask-Mail if configured; otherwise log the message.
    Returns True if sends or logs successfully.
    """
    if not recipient:
        return False
    if mail:
        try:
            msg = Message(subject=subject, recipients=[recipient])
            msg.body = body
            if html:
                msg.html = html
            mail.send(msg)
            current_app.logger.info("Email sent to %s subject=%s", recipient, subject)
            return True
        except Exception:
            current_app.logger.exception("Failed sending email via Flask-Mail")
            return False
    else:
        # fallback: log the message so developer can copy link/otp from logs
        current_app.logger.info("Mail not configured. Email to %s | subject=%s\n%s", recipient, subject, body)
        return False

def call_location_api(path, params=None):
    """
    Call external location API (provider-specific) using API_BASE and API_KEY from .env.
    Returns parsed JSON or None on error. This wrapper accepts endpoints like '/countries'
    or '/countries/{iso2}/states' etc.
    """
    if not API_BASE or not API_KEY:
        current_app.logger.debug("Location API not configured (API_BASE/API_KEY missing).")
        return None
    url = f"{API_BASE.rstrip('/')}/{path.lstrip('/')}"
    # Many providers expect X-CSCAPI-KEY header; also include Authorization as fallback
    headers = {
        "Accept": "application/json",
        "X-CSCAPI-KEY": API_KEY,
        "Authorization": API_KEY
    }
    try:
        resp = requests.get(url, headers=headers, params=params, timeout=8)
        if resp.status_code == 200:
            j = resp.json()
            # some providers wrap result in {"data": [...]}
            if isinstance(j, dict) and "data" in j:
                return j["data"]
            return j
        current_app.logger.error("Location API returned %s: %s", resp.status_code, resp.text)
        return None
    except Exception:
        current_app.logger.exception("Location API request failed")
        return None

# Normalizers: convert provider-specific shapes into consistent small dicts
def normalize_countries(raw):
    out = []
    if not raw:
        return out
    for item in raw:
        if not isinstance(item, dict):
            continue
        iso = item.get('iso2') or item.get('code') or item.get('country_code') or item.get('iso')
        name = item.get('name') or item.get('country') or item.get('full_name')
        if iso and name:
            out.append({'iso2': iso, 'name': name})
        else:
            # fallback: first two keys
            keys = list(item.keys())
            if len(keys) >= 2:
                out.append({'iso2': str(item.get(keys[0])), 'name': str(item.get(keys[1]))})
    return out

def normalize_states(raw):
    out = []
    if not raw:
        return out
    for item in raw:
        if not isinstance(item, dict):
            continue
        state_code = item.get('iso2') or item.get('code') or item.get('state_code') or item.get('iso')
        name = item.get('name') or item.get('state') or item.get('full_name')
        sid = item.get('id') or item.get('state_id')
        out.append({'state_code': state_code or (sid and str(sid)), 'name': name or '', 'id': sid})
    return out

def normalize_cities(raw):
    out = []
    if not raw:
        return out
    for item in raw:
        if not isinstance(item, dict):
            continue
        cid = item.get('id') or item.get('city_id') or None
        name = item.get('name') or item.get('city') or ''
        out.append({'id': cid, 'name': name})
    return out

# --- Location getters with DB fallback -------------------------------------
def get_countries():
    raw = call_location_api('/countries')
    if raw:
        return normalize_countries(raw)
    # db fallback if you have tables 'countries'
    try:
        db = get_db()
        cur = db.cursor(dictionary=True)
        cur.execute("SELECT code AS iso2, name FROM countries ORDER BY name;")
        rows = cur.fetchall()
        cur.close()
        return [{'iso2': r['iso2'], 'name': r['name']} for r in rows] if rows else []
    except Exception:
        current_app.logger.debug("No countries via DB fallback")
        return []

def get_states(country_code):
    raw = call_location_api(f'/countries/{country_code}/states')
    if raw:
        return normalize_states(raw)
    try:
        db = get_db()
        cur = db.cursor(dictionary=True)
        cur.execute("SELECT code AS state_code, name FROM states WHERE country_code=%s ORDER BY name;", (country_code,))
        rows = cur.fetchall()
        cur.close()
        return [{'state_code': r['state_code'], 'name': r['name']} for r in rows] if rows else []
    except Exception:
        current_app.logger.debug("No states via DB fallback")
        return []

def get_cities(country_code, state_code):
    raw = call_location_api(f'/countries/{country_code}/states/{state_code}/cities')
    if raw:
        return normalize_cities(raw)
    try:
        db = get_db()
        cur = db.cursor(dictionary=True)
        cur.execute("SELECT city_id AS id, name FROM cities WHERE country_code=%s AND state_code=%s ORDER BY name;",
                    (country_code, state_code))
        rows = cur.fetchall()
        cur.close()
        return [{'id': r['id'], 'name': r['name']} for r in rows] if rows else []
    except Exception:
        current_app.logger.debug("No cities via DB fallback")
        return []

COUNTRY_API_BASE_URL = API_BASE
COUNTRY_API_KEY= API_KEY

@auth_bp.route('/api/locations/countries')
@login_required
def get_countries_api():
    """API proxy to fetch countries, using credentials from config."""
    api_url = current_app.config.get('COUNTRY_API_BASE_URL')
    api_key = current_app.config.get('COUNTRY_API_KEY')

    if not api_url or not api_key:
        current_app.logger.error("COUNTRY_API_BASE_URL or COUNTRY_API_KEY is not configured in .env/config.")
        return jsonify({"error": "Location service is not configured."}), 503

    headers = {'X-CSCAPI-KEY': api_key}
    try:
        response = requests.get(f"{api_url}/countries", headers=headers, timeout=8)
        response.raise_for_status()
        return jsonify(response.json())
    except requests.exceptions.RequestException as e:
        current_app.logger.error(f"Could not fetch countries from external API: {e}")
        return jsonify({"error": "Could not load countries"}), 500

@auth_bp.route('/api/locations/countries/<string:country_iso>/states')
@login_required
def get_states_api(country_iso):
    """API proxy to fetch states for a given country."""
    api_url = current_app.config.get('COUNTRY_API_BASE_URL')
    api_key = current_app.config.get('COUNTRY_API_KEY')
    if not api_url or not api_key:
        return jsonify({"error": "Location service is not configured."}), 503

    headers = {'X-CSCAPI-KEY': api_key}
    url = f"{api_url}/countries/{country_iso}/states"
    try:
        response = requests.get(url, headers=headers, timeout=8)
        response.raise_for_status()
        return jsonify(response.json())
    except requests.exceptions.RequestException as e:
        current_app.logger.error(f"Could not fetch states for {country_iso}: {e}")
        return jsonify({"error": "Could not load states"}), 500

@auth_bp.route('/api/locations/countries/<string:country_iso>/states/<string:state_iso>/cities')
@login_required
def get_cities_api(country_iso, state_iso):
    """API proxy to fetch cities for a given state."""
    api_url = current_app.config.get('COUNTRY_API_BASE_URL')
    api_key = current_app.config.get('COUNTRY_API_KEY')
    if not api_url or not api_key:
        return jsonify({"error": "Location service is not configured."}), 503

    headers = {'X-CSCAPI-KEY': api_key}
    url = f"{api_url}/countries/{country_iso}/states/{state_iso}/cities"
    try:
        response = requests.get(url, headers=headers, timeout=8)
        response.raise_for_status()
        return jsonify(response.json())
    except requests.exceptions.RequestException as e:
        current_app.logger.error(f"Could not fetch cities for {country_iso}/{state_iso}: {e}")
        return jsonify({"error": "Could not load cities"}), 500
    
# ---------------- Location API endpoints (unchanged) ------------------------
@auth_bp.route('/api/countries')
def api_countries():
    try:
        arr = get_countries() or []
        return jsonify(arr)
    except Exception:
        current_app.logger.exception("api_countries failed")
        return jsonify([])

@auth_bp.route('/api/states/<country_code>')
def api_states(country_code):
    try:
        arr = get_states(country_code) or []
        return jsonify(arr)
    except Exception:
        current_app.logger.exception("api_states failed")
        return jsonify([])

@auth_bp.route('/api/cities/<country_code>/<state_code>')
def api_cities(country_code, state_code):
    try:
        arr = get_cities(country_code, state_code) or []
        return jsonify(arr)
    except Exception:
        current_app.logger.exception("api_cities failed")
        return jsonify([])


# ---------------------------------------------------------------------------

# ---------- Routes (preserve & extend original behavior) -------------------

@auth_bp.route('/')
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

    return render_template(
        'index.html', 
        recent_products=recent_products, 
        cart_count=cart_count,
        wishlist_count=wishlist_count, 
        categories=main_categories  # Pass the clean data to the template
    )

# --- captcha refresh ---
@auth_bp.route('/refresh_captcha', methods=['GET'])
def refresh_captcha():
    session['captcha'] = generate_captcha()
    return jsonify({'captcha_text': session['captcha']})

# --- login route (keeps previous behavior, safe redirect via next param) ---
@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    next_url = request.args.get('next') or request.form.get('next') or None

    if request.method == 'POST':
        identifier = request.form.get('identifier', '').strip()
        password = request.form.get('password', '')
        captcha_input = request.form.get('captcha', '').strip().upper()

        if 'captcha' not in session or captcha_input != session.get('captcha', '').upper():
            flash('Invalid CAPTCHA. Please try again.', 'danger')
            session['captcha'] = generate_captcha()
            redirect_url = url_for('auth.login', next=next_url) if next_url else url_for('auth.login')
            return redirect(redirect_url)

        db = get_db()
        cursor = db.cursor(dictionary=True)
        cursor.execute(
            "SELECT user_id, full_name, role, password_hash, is_active, profile_image FROM users WHERE email = %s OR phone = %s",
            (identifier, identifier)
        )
        user = cursor.fetchone()

        if user and check_password_hash(user['password_hash'], password):
            if not user.get('is_active', True):
                flash('Your account is inactive or has been blocked. Please contact support.', 'danger')
                cursor.close()
                return redirect(url_for('auth.login'))

            # Clear session and set new user data
            session.clear()
            session['loggedin'] = True
            session['user_id'] = user['user_id']
            session['full_name'] = user['full_name']
            session['role'] = user['role']
            session['profile_image'] = f"images/profile_pics/{user['profile_image']}" if user['profile_image'] else 'images/default-avatar.jpg'

            # Update last_login timestamp
            try:
                update_cursor = db.cursor()
                update_cursor.execute("UPDATE users SET last_login = NOW() WHERE user_id = %s", (user['user_id'],))
                db.commit()
                update_cursor.close()
            except Exception as e:
                db.rollback()
                current_app.logger.error(f"Failed to update last_login for user {user['user_id']}: {e}")

            # Role-specific checks and redirection logic
            if user['role'] == 'seller':
                cursor.execute("SELECT verification_status FROM sellers WHERE seller_id = %s", (user['user_id'],))
                seller_status = cursor.fetchone()
                if not seller_status or seller_status.get('verification_status') != 'approved':
                    session.clear()
                    flash('Your seller account is still pending approval or has been rejected.', 'warning')
                    cursor.close()
                    return redirect(url_for('auth.login'))
            
            cursor.close()

            # The redirection logic with the safety check
            if next_url and is_safe_redirect_url(next_url):
                return redirect(next_url)
            
            # Default role-based redirection if no safe 'next' URL is provided
            if user['role'] == 'admin':
                return redirect(url_for('admin.dashboard'))
            elif user['role'] == 'seller':
                return redirect(url_for('seller.dashboard'))
            else: # Defaults to a buyer or general user
                return redirect(url_for('buyer.dashboard'))
        else:
            flash('Invalid email/phone or password. Please try again.', 'danger')
            if cursor:
                cursor.close()
            session['captcha'] = generate_captcha()
            redirect_url = url_for('auth.login', next=next_url) if next_url else url_for('auth.login')
            return redirect(redirect_url)

    session['captcha'] = generate_captcha()
    return render_template('auth/login.html', captcha_text=session['captcha'])


# --- register (keeps original behavior + send registration email) ---
@auth_bp.route('/register', methods=['GET', 'POST'])
def register():
    db = get_db()
    cursor = db.cursor(dictionary=True)

    if request.method == 'POST':
        role = request.form.get('role', 'buyer')
        full_name = request.form.get('full_name', '').strip()
        email = request.form.get('email', '').strip()
        phone = request.form.get('phone', '').strip()
        password = request.form.get('password', '').strip()

        if not full_name or not email or not password:
            flash('Please fill required fields.', 'danger')
            return redirect(url_for('auth.register'))

        password_hash = generate_password_hash(password)
        try:
            # uniqueness check
            cursor.execute("SELECT user_id FROM users WHERE email = %s OR phone = %s", (email, phone))
            if cursor.fetchone():
                flash('An account with this email or phone already exists.', 'danger')
                return redirect(url_for('auth.register'))

            # insert into users
            cursor.execute(
                "INSERT INTO users (full_name, email, phone, password_hash, role) VALUES (%s,%s,%s,%s,%s)",
                (full_name, email, phone, password_hash, role)
            )
            user_id = cursor.lastrowid

            if role == 'buyer':
                default_address = request.form.get('default_address', '').strip()
                default_country = request.form.get('country', '').strip()
                default_state = request.form.get('state', '').strip()
                default_city = request.form.get('city', '').strip()
                default_zip = request.form.get('zip_code', '').strip()

                cursor.execute("""
                    INSERT INTO buyers (buyer_id, default_address, default_country, default_state, default_city, default_zip_code)
                    VALUES (%s,%s,%s,%s,%s,%s)
                """, (user_id, default_address, default_country, default_state, default_city, default_zip))

                db.commit()

                # Send themed welcome email to the new buyer
                try:
                    html_body = render_template('emails/welcome.html', user_name=full_name)
                    send_email(
                        recipient=email,
                        subject="Welcome to Gadgetmart!",
                        body=f"Hello {full_name},\n\nWelcome to Gadgetmart! Your account has been created successfully.",
                        html=html_body
                    )
                except Exception as e:
                    current_app.logger.error(f"Failed to send welcome email to {email}: {e}")

                flash('Buyer account created. Please sign in.', 'success')

            else: # Role is 'seller'
                business_name = request.form.get('business_name', '').strip()
                business_address = request.form.get('business_address', '').strip()
                business_country = request.form.get('business_country', '').strip()
                business_state = request.form.get('business_state', '').strip()
                business_city = request.form.get('business_city', '').strip()
                tax_id = request.form.get('tax_id', '').strip()
                website_url = request.form.get('website_url', '').strip()

                cursor.execute("""
                    INSERT INTO sellers (
                        seller_id, business_name, business_address, business_city,
                        business_state, business_country, tax_id, website_url, verification_status
                    ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
                """, (user_id, business_name, business_address, business_city,
                      business_state, business_country, tax_id, website_url, 'pending'))

                db.commit()

                # Send themed "pending approval" email to the new seller
                try:
                    html_body = render_template('emails/approval_status.html',
                                                user_name=full_name,
                                                status='pending',
                                                item_type='Seller Account',
                                                reason=None) # No reason needed for initial pending status
                    send_email(
                        recipient=email,
                        subject="Gadgetmart - Seller Registration Received",
                        body=f"Hello {full_name},\n\nYour seller account application has been received and is now pending review.",
                        html=html_body
                    )
                except Exception as e:
                    current_app.logger.error(f"Failed to send seller registration email to {email}: {e}")

                flash('Seller account created and is pending admin approval.', 'info')

            cursor.close()
            return redirect(url_for('auth.login'))

        except mysql.connector.Error as err:
            db.rollback()
            current_app.logger.exception("DB error on register")
            flash(f"Database error: {err}", 'danger')
            cursor.close()
            return redirect(url_for('auth.register'))

    # GET: load countries for selects
    cursor.close()
    countries = get_countries() or []
    countries_map = {c.get('iso2'): c.get('name') for c in countries} if countries else {}
    return render_template('auth/register.html', countries=countries_map)


# --- logout ---
@auth_bp.route('/logout')
def logout():
    session.clear()
    flash('You have been logged out.', 'success')
    return redirect(url_for('auth.login'))

# --- profile and edit (unchanged behavior but kept robust) ---

@auth_bp.route('/profile')
@login_required
def profile():
    """
    A unified profile route that fetches data based on the user's role
    and translates location codes into full names.
    """
    user_id = session.get('user_id')
    role = session.get('role')
    db = get_db()
    cursor = db.cursor(dictionary=True)
    
    try:
        profile_data = {}
        
        # 1. Fetch the base user data and role-specific data
        if role == 'seller':
            cursor.execute("""
                SELECT u.user_id, u.full_name, u.email, u.role, u.gender, u.profile_image, u.created_at,
                       s.business_name, s.business_address, s.business_description,
                       s.business_country AS country_code, s.business_state AS state_code, 
                       s.business_city AS city_name, s.business_zip_code AS zip_code,
                       s.verification_status
                FROM users u LEFT JOIN sellers s ON u.user_id = s.seller_id
                WHERE u.user_id = %s
            """, (user_id,))
        elif role == 'buyer':
            cursor.execute("""
                SELECT u.user_id, u.full_name, u.email, u.role, u.gender, u.profile_image, u.created_at,
                       b.default_address AS address, b.default_country AS country_code, 
                       b.default_state AS state_code, b.default_city AS city_name, b.default_zip_code AS zip_code,
                       (SELECT COUNT(o.order_id) FROM orders o WHERE o.buyer_id = u.user_id) as total_orders
                FROM users u LEFT JOIN buyers b ON u.user_id = b.buyer_id
                WHERE u.user_id = %s
            """, (user_id,))
        else: # Admin
            cursor.execute("""
                SELECT user_id, full_name, email, role, gender, profile_image, created_at 
                FROM users WHERE user_id = %s
            """, (user_id,))
        
        profile_data = cursor.fetchone()

        if not profile_data:
            flash('User not found.', 'danger')
            return redirect(url_for('auth.login'))

        # 2. Translate location codes to names, using defensive access
        country_code = profile_data.get('country_code')
        state_code = profile_data.get('state_code')
        
        profile_data['country_name'] = country_code
        profile_data['state_name'] = state_code

        # Assuming get_countries and get_states are defined elsewhere and work correctly
        if country_code:
            all_countries = get_countries()
            country_match = next((c for c in all_countries if c.get('iso2') == country_code), None)
            if country_match:
                profile_data['country_name'] = country_match.get('name')

            if state_code and country_code:
                all_states = get_states(country_code)
                state_match = next((s for s in all_states if s.get('state_code') == state_code), None)
                if state_match:
                    profile_data['state_name'] = state_match.get('name')
        
        return render_template('shared/profile.html', profile=profile_data)

    except Exception as e:
        current_app.logger.error(f"Error fetching profile data for user {user_id}: {e}", exc_info=True)
        flash('An error occurred while fetching your profile.', 'danger')
        return redirect(url_for('auth.homepage'))
    finally:
        if cursor: cursor.close()



@auth_bp.route('/edit_profile', methods=['GET', 'POST'])
@login_required
def edit_profile():
    user_id = session['user_id']
    role = session['role']
    db = get_db()

    # --- HANDLE FORM SUBMISSION (POST Request) ---
    if request.method == 'POST':
        try:
            update_cursor = db.cursor()
            
            # --- Common User Table Update (now includes gender) ---
            full_name = request.form.get('full_name')
            gender = request.form.get('gender')
            update_cursor.execute(
                "UPDATE users SET full_name = %s, gender = %s WHERE user_id = %s",
                (full_name, gender, user_id)
            )
            session['full_name'] = full_name

            # --- Profile Picture Upload ---
            if 'profile_picture' in request.files and request.files['profile_picture'].filename != '':
                file = request.files['profile_picture']
                filename = save_image(file,subfolder='profile_pics', output_size=(800, 800))
                update_cursor.execute("UPDATE users SET profile_image = %s WHERE user_id = %s", (filename, user_id))
                session['profile_image'] = f'images/profile_pics/{filename}'

            # --- Role-Specific Table Updates ---
            if role == 'seller':
                business_name = request.form.get('business_name')
                business_address = request.form.get('business_address')
                business_description = request.form.get('business_description')
                country_code = request.form.get('country')
                state_code = request.form.get('state')
                city_name = request.form.get('city')
                business_zip_code = request.form.get('zip_code')
                update_cursor.execute(
                    """UPDATE sellers SET business_name = %s, business_address = %s, 
                       business_description = %s, business_country = %s, 
                       business_state = %s, business_city = %s,business_zip_code = %s
                       WHERE seller_id = %s""",
                    (business_name, business_address, business_description, country_code, state_code, city_name,business_zip_code,user_id)
                )
            elif role == 'buyer':
                default_address = request.form.get('default_address')
                country_code = request.form.get('country')
                state_code = request.form.get('state')
                city_name = request.form.get('city')
                default_zip_code = request.form.get('zip_code')
                update_cursor.execute(
                    """UPDATE buyers SET default_address = %s, default_country = %s, 
                       default_state = %s, default_city = %s, default_zip_code = %s
                       WHERE buyer_id = %s""",
                    (default_address, country_code, state_code, city_name,default_zip_code, user_id)
                )
            
            db.commit()
            update_cursor.close()
            flash('Your profile has been updated successfully!', 'success')
            return redirect(url_for('auth.profile'))

        except Exception as e:
            db.rollback()
            current_app.logger.error(f"Error updating profile for user {user_id}: {e}", exc_info=True)
            flash('An error occurred while updating your profile.', 'danger')

    # --- DISPLAY THE FORM (GET Request) ---
    try:
        # The GET logic from the previous answer is already robust and joins correctly.
        # No changes are needed here.
        cursor = db.cursor(dictionary=True)
        if role == 'seller':
            cursor.execute("SELECT u.*, s.business_name, s.business_address, s.business_description, s.business_country, s.business_state, s.business_city, s.business_zip_code FROM users u LEFT JOIN sellers s ON u.user_id = s.seller_id WHERE u.user_id = %s", (user_id,))
        elif role == 'buyer':
            cursor.execute("SELECT u.*, b.default_address, b.default_country, b.default_state, b.default_city, b.default_zip_code FROM users u LEFT JOIN buyers b ON u.user_id = b.buyer_id WHERE u.user_id = %s", (user_id,))
        else: # Admin
            cursor.execute("SELECT * FROM users WHERE user_id = %s", (user_id,))
        user_data = cursor.fetchone()
        cursor.close()
        
        if not user_data:
            flash('User not found.', 'danger')
            return redirect(url_for('auth.login'))

        return render_template('shared/edit_profile.html', user=user_data)
        
    except Exception as e:
        current_app.logger.error(f"Error fetching data for edit profile page: {e}", exc_info=True)
        flash('Could not load your profile data.', 'danger')
        return redirect(url_for('auth.profile'))




# ---------------- Forgot / Reset Password (token + OTP) --------------------

@auth_bp.route('/forgot_password', methods=['GET', 'POST'])
def forgot_password():
    if request.method == 'POST':
        email = request.form.get('email', '').strip()
        db = get_db()
        cur = db.cursor(dictionary=True)
        cur.execute("SELECT user_id, full_name FROM users WHERE email = %s", (email,))
        user = cur.fetchone()
        cur.close()
        if not user:
            flash("Email not found.", "danger")
            return redirect(url_for('auth.forgot_password'))

        # Generate OTP
        otp = generate_otp()
        session['reset_email'] = email
        session['reset_otp'] = otp
        session['reset_otp_expires'] = time.time() + OTP_TTL # OTP_TTL is 600 seconds (10 mins)

        # --- MODIFICATION START ---
        # Send themed HTML email with the OTP
        try:
            # For this email, we also need the user's name, which we already fetched.
            user_name = user.get('full_name', 'there') # Fallback to 'there' if name is not found
            html_body = render_template('emails/otp_verification.html',
                                        user_name=user_name,
                                        otp=otp)
            
            # The plain-text body is still a good fallback
            plain_text_body = (
                f"Hello {user_name},\n\n"
                f"Your One-Time Password (OTP) to reset your password is: {otp}\n"
                f"This OTP expires in {int(OTP_TTL/60)} minutes.\n\n"
                "If you did not request this, please ignore this message.\n\n"
                "Gadgetmart Team"
            )
            
            send_email(
                recipient=email,
                subject="Gadgetmart - Your Password Reset OTP",
                body=plain_text_body,
                html=html_body
            )
        except Exception as e:
            current_app.logger.error(f"Failed to send OTP email to {email}: {e}")
        # --- MODIFICATION END ---

        flash("If an account with that email exists, we've sent password reset instructions.", "info")
        # Redirect to the page where the user enters the OTP
        return redirect(url_for('auth.reset_password_otp'))

    return render_template('auth/forgot_password.html')

@auth_bp.route('/reset_password_otp', methods=['GET', 'POST'])
def reset_password_otp():
    """
    Reset password using OTP:
      - user must provide the OTP sent via email and the new password
      - session stores reset_otp and reset_email from forgot_password
      - we check expiry and OTP match then update password
    """
    if request.method == 'POST':
        otp_input = request.form.get('otp', '').strip()
        new_password = request.form.get('new_password', '').strip()
        confirm_password = request.form.get('confirm_password', '').strip()

        if not new_password or len(new_password) < 6:
            flash("Password must be at least 6 characters.", "danger")
            return redirect(url_for('auth.reset_password_otp'))

        if new_password != confirm_password:
            flash("Passwords do not match.", "danger")
            return redirect(url_for('auth.reset_password_otp'))

        # verify session OTP
        stored_otp = session.get('reset_otp')
        expires = session.get('reset_otp_expires', 0)
        reset_email = session.get('reset_email')

        if not stored_otp or not reset_email or time.time() > expires:
            flash("OTP expired or session invalid. Request a new reset.", "danger")
            session.pop('reset_otp', None)
            session.pop('reset_email', None)
            session.pop('reset_otp_expires', None)
            return redirect(url_for('auth.forgot_password'))

        if otp_input != stored_otp:
            flash("Invalid OTP. Please check the email and try again.", "danger")
            return redirect(url_for('auth.reset_password_otp'))

        # all good: update password
        hashed = sha256.hash(new_password)
        db = get_db()
        cur = db.cursor()
        cur.execute("UPDATE users SET password_hash = %s WHERE email = %s", (hashed, reset_email))
        db.commit()
        cur.close()

        # clear session OTP info
        session.pop('reset_otp', None)
        session.pop('reset_email', None)
        session.pop('reset_otp_expires', None)

        flash("Password reset successful. You can now log in.", "success")
        return redirect(url_for('auth.login'))

    return render_template('auth/reset_password_otp.html')

@auth_bp.route('/reset_password/<token>', methods=['GET', 'POST'])
def reset_password(token):
    """
    Original token-based reset (preserved). Token is time-limited (1 hour).
    """
    try:
        email = serializer.loads(token, salt='password-reset-salt', max_age=3600)
    except SignatureExpired:
        flash('The reset link has expired. Request a new one.', 'danger')
        return redirect(url_for('auth.forgot_password'))
    except BadSignature:
        flash('Invalid reset token.', 'danger')
        return redirect(url_for('auth.forgot_password'))

    if request.method == 'POST':
        new_password = request.form.get('password', '').strip()
        confirm_password = request.form.get('confirm_password', '').strip()
        if not new_password or len(new_password) < 6:
            flash('Password must be at least 6 characters.', 'danger')
            return redirect(url_for('auth.reset_password', token=token))
        if new_password != confirm_password:
            flash('Passwords do not match.', 'danger')
            return redirect(url_for('auth.reset_password', token=token))

        hashed = sha256.hash(new_password)
        db = get_db()
        cur = db.cursor()
        cur.execute("UPDATE users SET password_hash = %s WHERE email = %s", (hashed, email))
        db.commit()
        cur.close()
        flash('Password reset successful. You can now login.', 'success')
        return redirect(url_for('auth.login'))

    # GET: show reset form (token must be valid)
    return render_template('auth/reset_password.html', token=token)

@auth_bp.route('/change_password', methods=['GET', 'POST'])
@login_required
def change_password():
    # The GET request simply shows the page
    if request.method == 'GET':
        return render_template('shared/change_password.html')

    # The POST request is for AJAX calls
    if request.method == 'POST':
        user_id = session['user_id']
        
        current_password = request.form.get('current_password')
        new_password = request.form.get('new_password')
        confirm_password = request.form.get('confirm_password')

        # 1. Explicitly check if any field is missing
        if not all([current_password, new_password, confirm_password]):
            return jsonify({"error": "All password fields are required."}), 400
            
        # 2. Server-Side validation
        if new_password != confirm_password:
            return jsonify({"error": "New password and confirm password do not match."}), 400
        
        db = get_db()
        cursor = db.cursor(dictionary=True)
        
        try:
            # 3. Get the user's current hash from the database
            cursor.execute("SELECT password_hash FROM users WHERE user_id = %s", (user_id,))
            user = cursor.fetchone()

            # 4. Securely check the current password
            if not user or not check_password_hash(user['password_hash'], current_password):
                return jsonify({"error": "Your current password is incorrect."}), 401 # 401 Unauthorized

            # 5. Hash and update the new password
            new_password_hash = generate_password_hash(new_password)
            
            update_cursor = db.cursor()
            update_cursor.execute(
                "UPDATE users SET password_hash = %s WHERE user_id = %s",
                (new_password_hash, user_id)
            )
            db.commit()
            update_cursor.close()
            
            return jsonify({"message": "Your password has been updated successfully!"}), 200

        except Exception as e:
            db.rollback()
            current_app.logger.error(f"FATAL ERROR changing password for user {user_id}: {e}", exc_info=True)
            return jsonify({"error": "An internal server error occurred. Please try again."}), 500
        finally:
            if 'cursor' in locals() and cursor: cursor.close()
# ---------------------------------------------------------------------------

@auth_bp.route('/search')
def search_page():
    db = get_db()
    cursor = db.cursor(dictionary=True)
    try:
        # Categories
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

        # Max price
        cursor.execute("SELECT CEIL(MAX(price)) as max_price FROM products WHERE approval_status='approved' AND is_active=TRUE")
        max_price_result = cursor.fetchone()
        max_price = max_price_result['max_price'] if max_price_result and max_price_result['max_price'] else 50000

        # ✅ Pass brands to template
        cursor.execute("SELECT DISTINCT brand as name FROM products WHERE brand IS NOT NULL AND brand <> '' ORDER BY brand ASC")
        brands = cursor.fetchall()

        

        return render_template('search.html',
                               categories=categories,
                               max_price=max_price,
                               brands=brands)  # <-- added
    finally:
        cursor.close()


@auth_bp.route('/api/search')
def search_api():
    db = get_db()
    cursor = db.cursor(dictionary=True)
    try:
        search_query = request.args.get('q', '').strip()
        category_ids = request.args.getlist('category')
        brand_filters = request.args.getlist('brand')
        rating = request.args.get('rating', type=int)
        availability = request.args.get('availability')
        min_price = request.args.get('min_price', type=float, default=0)
        max_price = request.args.get('max_price', type=float, default=None)
        sort_by = request.args.get('sort', 'newest')

        base_query = """
            FROM products p
            LEFT JOIN (
                SELECT product_id, image_url FROM product_images WHERE is_primary=TRUE
            ) pi ON p.product_id = pi.product_id
            JOIN subcategories sc ON p.subcategory_id = sc.subcategory_id
        """

        conditions = ["p.approval_status='approved'", "p.is_active=TRUE"]
        params = []

        if search_query:
            conditions.append("(p.name LIKE %s OR p.description LIKE %s)")
            like = f"%{search_query}%"
            params.extend([like, like])

        if category_ids:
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
            conditions.append("p.stock_quantity > 0")

        if min_price is not None:
            conditions.append("p.price >= %s")
            params.append(min_price)

        if max_price is not None:
            conditions.append("p.price <= %s")
            params.append(max_price)

        where_clause = " WHERE " + " AND ".join(conditions)

        order_clause = "ORDER BY p.created_at DESC"
        if sort_by == 'price_asc': order_clause = "ORDER BY p.price ASC"
        elif sort_by == 'price_desc': order_clause = "ORDER BY p.price DESC"

        count_query = f"SELECT COUNT(DISTINCT p.product_id) as total {base_query} {where_clause}"
        data_query = f"""SELECT DISTINCT p.product_id,p.name,p.price,pi.image_url,p.created_at {base_query} {where_clause} {order_clause}"""

        # Execute paginated
        paginated_result = execute_paginated_query(data_query, tuple(params),
                                                   count_query, tuple(params))

        # Similar fallback
        if paginated_result["pagination"]["total_records"] == 0 and search_query:
            cursor.execute("""
                SELECT DISTINCT p.product_id, p.name, p.price, pi.image_url
                FROM products p
                LEFT JOIN (
                    SELECT product_id, image_url FROM product_images WHERE is_primary=TRUE
                ) pi ON p.product_id = pi.product_id
                WHERE p.approval_status='approved' AND p.is_active=TRUE
                AND (SOUNDEX(p.name) = SOUNDEX(%s) OR p.name LIKE %s)
                LIMIT 10
            """, (search_query, f"%{search_query[:4]}%"))
            similar = cursor.fetchall()
            
            return jsonify({
                "data": similar,
                "pagination": {"current_page": 1,
                               "total_pages": 1,
                               "total_records": len(similar)},
                "similar": True
            })

        return jsonify(paginated_result)
        

    except Exception as e:
        current_app.logger.error(f"Search API error: {e}", exc_info=True)
        return jsonify({
            "data": [],
            "pagination": {"current_page": 1, "total_pages": 1, "total_records": 0},
            "error": "An error occurred"
        }), 500
        
    finally:
        cursor.close()


@auth_bp.route('/products')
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


# @auth_bp.route('/api/products')
# def all_products_api():
#     """
#     API endpoint that performs the actual filtering and sorting of all products.
#     This version fixes the DISTINCT vs ORDER BY SQL error.
#     """
#     try:
#         db = get_db()
        
#         # --- GATHER ALL FILTER PARAMETERS (Unchanged) ---
#         category_ids = request.args.getlist('category')
#         subcategory_ids = request.args.getlist('subcategory')
#         brands = request.args.getlist('brand')
#         min_price = request.args.get('min_price', type=float)
#         max_price = request.args.get('max_price', type=float)
#         rating = request.args.get('rating', type=int)
#         sort_by = request.args.get('sort', 'newest')

#         # --- BUILD THE SQL QUERY SAFELY (Unchanged) ---
#         conditions = ["p.approval_status = 'approved'", "p.is_active = TRUE"]
#         params = []
#         if category_ids:
#             conditions.append(f"p.category_id IN ({', '.join(['%s'] * len(category_ids))})")
#             params.extend(category_ids)
#         if subcategory_ids:
#             conditions.append(f"p.subcategory_id IN ({', '.join(['%s'] * len(subcategory_ids))})")
#             params.extend(subcategory_ids)
#         if brands:
#             conditions.append(f"p.brand IN ({', '.join(['%s'] * len(brands))})")
#             params.extend(brands)
#         if rating:
#             conditions.append("p.rating >= %s")
#             params.append(rating)
#         if min_price is not None:
#             conditions.append("p.price >= %s")
#             params.append(min_price)
#         if max_price is not None:
#             conditions.append("p.price <= %s")
#             params.append(max_price)
            
#         # --- THIS IS THE PRIMARY FIX: Adjust ORDER BY and SELECT clauses ---
        
#         order_clause = "ORDER BY p.created_at DESC" # Default
#         extra_select_columns = ", p.created_at" # Default extra column for sorting
        
#         if sort_by == 'price_asc':
#             order_clause = "ORDER BY p.price ASC"
#             extra_select_columns = ", p.price" # price is already in the SELECT list
#         elif sort_by == 'price_desc':
#             order_clause = "ORDER BY p.price DESC"
#             extra_select_columns = ", p.price" # price is already in the SELECT list
#         elif sort_by == 'rating':
#             order_clause = "ORDER BY p.rating DESC"
#             extra_select_columns = ", p.rating" # Add rating to the SELECT list for sorting
            
#         where_clause = " WHERE " + " AND ".join(conditions)
        
#         base_query = f"""
#             FROM products p
#             LEFT JOIN (SELECT product_id, image_url FROM product_images WHERE is_primary = TRUE) pi ON p.product_id = pi.product_id
#             {where_clause}
#         """
        
#         count_query = f"SELECT COUNT(DISTINCT p.product_id) as total {base_query}"
        
#         # The data query now includes the extra column needed for the specific sort order
#         data_query = f"SELECT DISTINCT p.product_id, p.name, p.price, pi.image_url {extra_select_columns} {base_query} {order_clause}"
#         # --- END OF PRIMARY FIX ---
        
#         paginated_result = execute_paginated_query(data_query, tuple(params), count_query, tuple(params))
        
#         return jsonify(paginated_result)

#     except Exception as e:
#         current_app.logger.error(f"FATAL ERROR in all products API: {e}", exc_info=True)
#         return jsonify({
#             "error": "An error occurred while filtering products.",
#             "data": [],
#             "pagination": {"current_page": 1, "total_pages": 1, "total_records": 0}
#         }), 500

# gadget_mart/app/routes/auth.py


@auth_bp.route("/api/products")
def all_products_api():
    """
    Fetch all approved & active products with optional search and price filters.
    Supports sorting by newest, price, or rating and returns paginated JSON.
    """
    q = request.args.get("q", "")
    min_price = request.args.get("min_price", 0, type=float)
    max_price = request.args.get("max_price", 1e12, type=float)
    sort = request.args.get("sort", "newest")
    page = request.args.get("page", 1, type=int)
    limit = request.args.get("limit", 9, type=int)

    order_clause = {
        "newest": "ORDER BY created_at DESC",
        "price_asc": "ORDER BY price ASC",
        "price_desc": "ORDER BY price DESC",
        "rating": "ORDER BY rating DESC"
    }.get(sort, "ORDER BY created_at DESC")

    # Base WHERE + JOIN
    base_query = """
        FROM products p
        LEFT JOIN (
            SELECT product_id, image_url
            FROM product_images
            WHERE is_primary = TRUE
        ) pi ON p.product_id = pi.product_id
        WHERE p.approval_status = 'approved'
          AND p.is_active = TRUE
          AND p.price BETWEEN %s AND %s
    """

    params = [min_price, max_price]

    if q:
        base_query += " AND (p.name LIKE %s OR p.description LIKE %s)"
        like = f"%{q}%"
        params.extend([like, like])

    # ✅ Use GROUP BY to allow ORDER BY created_at
    data_query = f"""
        SELECT p.product_id,
               p.name,
               p.price,
               COALESCE(pi.image_url, '') AS image_url,
               MAX(p.created_at) AS created_at,
               COALESCE(p.rating, 0) AS rating
        {base_query}
        GROUP BY p.product_id, p.name, p.price, pi.image_url, p.rating
        {order_clause}
    """

    count_query = f"""
        SELECT COUNT(DISTINCT p.product_id)
        {base_query}
    """

    paginated_result = execute_paginated_query(
        data_query, tuple(params),
        count_query, tuple(params),
        page, limit
    )
    return jsonify(paginated_result)


@auth_bp.route('/category/<int:category_id>')
@auth_bp.route('/category/<int:category_id>/<int:subcategory_id>')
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


# @auth_bp.route('/api/category_products')
# def category_products_api():
#     """
#     API endpoint that performs the actual filtering and sorting of products
#     for a specific category page.
#     """
#     db = get_db()
#     cursor = db.cursor(dictionary=True)
#     try:
#         # --- GATHER ALL FILTER PARAMETERS ---
#         category_id = request.args.get('category_id', type=int)
#         subcategory_ids = request.args.getlist('subcategory')
#         min_price = request.args.get('min_price', type=float, default=0)
#         max_price = request.args.get('max_price', type=float)
#         sort_by = request.args.get('sort', 'newest')

#         if not category_id:
#             return jsonify({"error": "Category ID is required."}), 400

#         # --- BUILD THE SQL QUERY DYNAMICALLY ---
#         conditions = ["p.approval_status = 'approved'", "p.is_active = TRUE", "p.category_id = %s"]
#         params = [category_id]

#         if subcategory_ids:
#             sc_placeholders = ', '.join(['%s'] * len(subcategory_ids))
#             conditions.append(f"p.subcategory_id IN ({sc_placeholders})")
#             params.extend(subcategory_ids)

#         if min_price is not None: conditions.append("p.price >= %s"); params.append(min_price)
#         if max_price is not None: conditions.append("p.price <= %s"); params.append(max_price)
            
#         order_clause = "ORDER BY p.created_at DESC" # Default
#         if sort_by == 'price_asc': order_clause = "ORDER BY p.price ASC"
#         elif sort_by == 'price_desc': order_clause = "ORDER BY p.price DESC"
            
#         where_clause = " WHERE " + " AND ".join(conditions)
        
#         base_query = f"""
#             FROM products p
#             LEFT JOIN (
#                 SELECT product_id, image_url FROM product_images WHERE is_primary = TRUE
#             ) pi ON p.product_id = pi.product_id
#             {where_clause}
#         """
        
#         count_query = f"SELECT COUNT(DISTINCT p.product_id) as total {base_query}"
#         data_query = f"SELECT DISTINCT p.product_id, p.name, p.price, pi.image_url {base_query} {order_clause}"
        
#         paginated_result = execute_paginated_query(data_query, tuple(params), count_query, tuple(params))
#         return jsonify(paginated_result)

#     except Exception as e:
#         current_app.logger.error(f"Error in category products API: {e}", exc_info=True)
#         return jsonify({"error": "An error occurred during search."}), 500
#     finally:
#         if cursor: cursor.close()
@auth_bp.route("/api/products/category/<int:category_id>")
def category_products_api(category_id):
    """
    Same as all_products_api but filters by category_id.
    """
    q = request.args.get("q", "")
    min_price = request.args.get("min_price", 0, type=float)
    max_price = request.args.get("max_price", 1e12, type=float)
    sort = request.args.get("sort", "newest")
    page = request.args.get("page", 1, type=int)
    limit = request.args.get("limit", 9, type=int)

    order_clause = {
        "newest": "ORDER BY created_at DESC",
        "price_asc": "ORDER BY price ASC",
        "price_desc": "ORDER BY price DESC",
        "rating": "ORDER BY rating DESC"
    }.get(sort, "ORDER BY created_at DESC")

    base_query = """
        FROM products p
        LEFT JOIN (
            SELECT product_id, image_url
            FROM product_images
            WHERE is_primary = TRUE
        ) pi ON p.product_id = pi.product_id
        WHERE p.approval_status = 'approved'
          AND p.is_active = TRUE
          AND p.category_id = %s
          AND p.price BETWEEN %s AND %s
    """

    params = [category_id, min_price, max_price]

    if q:
        base_query += " AND (p.name LIKE %s OR p.description LIKE %s)"
        like = f"%{q}%"
        params.extend([like, like])

    data_query = f"""
        SELECT p.product_id,
               p.name,
               p.price,
               COALESCE(pi.image_url, '') AS image_url,
               MAX(p.created_at) AS created_at,
               COALESCE(p.rating, 0) AS rating
        {base_query}
        GROUP BY p.product_id, p.name, p.price, pi.image_url, p.rating
        {order_clause}
    """

    count_query = f"""
        SELECT COUNT(DISTINCT p.product_id)
        {base_query}
    """

    paginated_result = execute_paginated_query(
        data_query, tuple(params),
        count_query, tuple(params),
        page, limit
    )
    return jsonify(paginated_result)

# @auth_bp.route('/product/<int:product_id>')
# def product_detail_page(product_id):
#     """
#     Renders the detailed view of a single product for any user.
#     """
#     db = get_db()
#     cursor = db.cursor(dictionary=True)
#     try:
#         # Fetch the core product details, joining to get seller and category names
#         cursor.execute("""
#             SELECT p.*, u.full_name as seller_name, c.name as category_name, sc.name as subcategory_name
#             FROM products p
#             JOIN users u ON p.seller_id = u.user_id
#             JOIN subcategories sc ON p.subcategory_id = sc.subcategory_id
#             JOIN categories c ON p.category_id = c.category_id
#             WHERE p.product_id = %s AND p.approval_status = 'approved' AND p.is_active = TRUE
#         """, (product_id,))
#         product = cursor.fetchone()
        
#         # If product not found or not approved, redirect to a safe page
#         if not product:
#             flash('Product not found or is currently unavailable.', 'warning')
#             return redirect(url_for('main.all_products_page'))

#         # Fetch all images for this product, primary first
#         cursor.execute("""
#             SELECT image_url, is_primary FROM product_images 
#             WHERE product_id = %s ORDER BY is_primary DESC, display_order ASC
#         """, (product_id,))
#         images = cursor.fetchall()
        
#         # Fetch all specifications for this product
#         cursor.execute("""
#             SELECT spec_key, spec_value FROM product_specifications 
#             WHERE product_id = %s ORDER BY display_order ASC
#         """, (product_id,))
#         specifications = cursor.fetchall()
        
#         # Pass all data to a new, shared template
#         return render_template('shared/product_detail.html', product=product, images=images, specifications=specifications)
#     except Exception as e:
#         current_app.logger.error(f"Error fetching product detail for product {product_id}: {e}", exc_info=True)
#         flash("Could not retrieve the product details.", "danger")
#         return redirect(url_for('auth.all_products_page'))
#     finally:
#         if cursor: cursor.close()

@auth_bp.route('/product/<int:product_id>')
def product_detail_page(product_id):
    db = get_db()
    cursor = db.cursor(dictionary=True)
    try:
        cursor.execute("""
            SELECT 
                p.*, 
                u.full_name as seller_name, 
                c.name as category_name, 
                sc.name as subcategory_name
            FROM products p
            JOIN users u ON p.seller_id = u.user_id
            JOIN subcategories sc ON p.subcategory_id = sc.subcategory_id
            JOIN categories c ON sc.category_id = c.category_id
            WHERE p.product_id = %s AND p.approval_status = 'approved' AND p.is_active = TRUE
        """, (product_id,))
        product = cursor.fetchone()
        
        if not product:
            flash('Product not found or is currently unavailable.', 'warning')
            return redirect(url_for('auth.all_products_page'))

        cursor.execute("""
            SELECT image_url, is_primary FROM product_images 
            WHERE product_id = %s ORDER BY is_primary DESC, display_order ASC
        """, (product_id,))
        images = cursor.fetchall()
        
        cursor.execute("""
            SELECT spec_key, spec_value FROM product_specifications 
            WHERE product_id = %s ORDER BY display_order ASC
        """, (product_id,))
        specifications = cursor.fetchall()
        
        similar_products = []
        cursor.execute("""
            SELECT p.product_id, p.name, p.price, pi.image_url 
            FROM products p
            LEFT JOIN (SELECT product_id, image_url FROM product_images WHERE is_primary = TRUE) pi 
                ON p.product_id = pi.product_id
            WHERE 
                p.subcategory_id = %s 
                AND p.product_id != %s
                AND p.approval_status = 'approved' AND p.is_active = TRUE
            LIMIT 4
        """, (product['subcategory_id'], product_id))
        similar_products = cursor.fetchall()

        is_buyer = session.get('role') == 'buyer'
        in_wishlist = False
        if is_buyer:
            cursor.execute("""
                SELECT wishlist_id FROM wishlist 
                WHERE buyer_id = %s AND product_id = %s
            """, (session['user_id'], product_id))
            if cursor.fetchone():
                in_wishlist = True

        return render_template(
            'shared/product_detail.html', 
            product=product, 
            images=images, 
            specifications=specifications,
            similar_products=similar_products,
            is_buyer=is_buyer,
            in_wishlist=in_wishlist
        )
    except Exception as e:
        current_app.logger.error(f"Error fetching product detail for product {product_id}: {e}", exc_info=True)
        flash("Could not retrieve the product details.", "danger")
        return redirect(url_for('auth.all_products_page'))
    finally:
        if cursor: cursor.close()