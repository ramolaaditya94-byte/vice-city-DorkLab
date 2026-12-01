"""Entry point for a production server such as Render:  waitress-serve --port=$PORT wsgi:app"""
from app import create_app

app = create_app()
