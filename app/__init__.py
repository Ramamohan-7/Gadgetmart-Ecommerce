# /app/__init__.py

from flask import Flask
from . import db
from flask_mail import Mail  # <--- 1. IMPORT Mail

# Create the mail instance in the global scope
mail = Mail() # <--- 2. CREATE the mail object

def create_app():
    """Application factory function."""
    app = Flask(__name__)

    # Load configuration from config.py which reads from .env
    app.config.from_object('config.Config')

    # print("\n\n==================== DEBUGGING EMAIL CONFIG ====================")
    # print(f"MAIL_USERNAME being used is: '{app.config.get('MAIL_USERNAME')}'")
    # print(f"MAIL_PASSWORD being used is: '{app.config.get('MAIL_PASSWORD')}'")
    # print("==============================================================\n\n")
    # # --------------------------------------------------------------------

    # Initialize extensions
    db.init_app(app)
    mail.init_app(app)

    # Import and register blueprints
    from .routes.auth import auth_bp
    from .routes.buyer import buyer_bp
    from .routes.seller import seller_bp
    from .routes.admin import admin_bp

    app.register_blueprint(auth_bp)
    # Note: Removed redundant url_prefix for buyer, seller, admin as it's already in the blueprint file
    app.register_blueprint(buyer_bp)
    app.register_blueprint(seller_bp)
    app.register_blueprint(admin_bp)

    return app