"""Configurações centrais do projeto (caminhos, credenciais e constantes)."""
import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Credenciais do Firebase: defina a variável de ambiente FIREBASE_CREDENTIALS
# ou coloque o arquivo "firebase-credentials.json" na raiz do projeto.
# NUNCA versione esse arquivo (ele já está no .gitignore).
FIREBASE_CREDENTIALS = os.getenv(
    "FIREBASE_CREDENTIALS", str(PROJECT_ROOT / "firebase-credentials.json")
)

# Onde os modelos treinados são salvos (pode ser sobrescrito por MODELS_DIR).
MODELS_DIR = Path(os.getenv("MODELS_DIR", PROJECT_ROOT / "models_saved"))

# Regras gerais
MAX_POKEMON_ID = 1025
DEFAULT_LEVEL = 50
TEAM_SIZE = 6
