# Role-based access control decorators
# /app/utils/decorators.py

from functools import wraps
from flask import session, flash, redirect, url_for

def login_required(f):
    """Ensures a user is logged in before accessing a view."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash('Please log in to access this page.', 'warning')
            return redirect(url_for('auth.login'))
        return f(*args, **kwargs)
    return decorated_function


def role_required(role_name):
    """
    Decorator to ensure user has the required role.
    Usage: @role_required('admin') or @role_required('seller')
    """
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if 'role' not in session or session['role'] != role_name:
                flash(
                    f'You do not have permission to access this page. Requires {role_name} role.',
                    'danger'
                )
                # Avoid recursion by redirecting only to safe dashboards
                if 'role' in session:
                    role = session['role']
                    if role == 'buyer':
                        return redirect(url_for('buyer.dashboard'))
                    elif role == 'seller':
                        return redirect(url_for('seller.dashboard'))
                    elif role == 'admin':
                        # already admin but mismatch context → send to login
                        return redirect(url_for('auth.login'))
                return redirect(url_for('auth.login'))
            return f(*args, **kwargs)
        return decorated_function
    return decorator

def seller_required(f):
    @wraps(f)
    @login_required
    @role_required('seller')
    def decorated_function(*args, **kwargs):
        return f(*args, **kwargs)
    return decorated_function