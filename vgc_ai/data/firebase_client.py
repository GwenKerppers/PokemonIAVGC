"""Inicialização única do Firebase/Firestore."""
import firebase_admin
from firebase_admin import credentials, firestore

from vgc_ai.config import FIREBASE_CREDENTIALS

if not firebase_admin._apps:
    firebase_admin.initialize_app(credentials.Certificate(FIREBASE_CREDENTIALS))

db = firestore.client()
