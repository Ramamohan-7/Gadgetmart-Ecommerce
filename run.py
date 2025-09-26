# Entry point to run the Flask app


# /run.py

from app import create_app

app = create_app()

if __name__ == '__main__':
    # Flask's development server will read FLASK_DEBUG from the .env file
    app.run()