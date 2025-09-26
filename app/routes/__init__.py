# Marks this folder as a package for route blueprints
# In app/__init__.py
from flask import Flask

def create_app():
    app = Flask(__name__)
    
    # ... configuration ...

    # Blueprints are imported INSIDE the function
    from .main import main_bp
    from .auth import auth_bp
    from .admin import admin_bp
    from .buyer import buyer_bp
    from .seller import seller_bp
    
    # Blueprints are registered on the 'app' instance created just moments ago
    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(buyer_bp)
    app.register_blueprint(seller_bp)   
    return app