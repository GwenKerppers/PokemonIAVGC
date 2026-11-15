"""Acesso aos dados no Firestore (bans, tabela de tipos, naturezas, etc.)."""
import random

from vgc_ai.data.firebase_client import db

def fetch_banned_pokemon():
    banned_pokemon_ref = db.collection('Bans').document('banned_pokemon')
    banned_pokemon_doc = banned_pokemon_ref.get()
    if banned_pokemon_doc.exists:
        return banned_pokemon_doc.to_dict()['banned_pokemon']
    return []

def fetch_type_chart():
    type_chart_ref = db.collection('type_chart')
    type_chart = {}
    for doc in type_chart_ref.stream():
        type_chart[doc.id] = doc.to_dict()
    return type_chart

def fetch_stat_multipliers():
    doc_ref = db.collection("stats").document("stat_stage_multipliers")
    doc = doc_ref.get()
    if doc.exists:
        return doc.to_dict()
    else:
        raise ValueError("Não foi possível carregar os multiplicadores de estágios de stats do Firebase")

def fetch_natures():
    natures_ref = db.collection('Natures')
    natures = {}
    for doc in natures_ref.stream():
        natures[doc.id] = doc.to_dict()
    return natures

def fetch_type_to_int():
    doc_ref = db.collection("types_id").document("type_to_int")
    doc = doc_ref.get()
    if doc.exists:
        return doc.to_dict()
    else:
        raise ValueError("Não foi possível carregar type_to_int do Firebase")


def get_random_nature(natures_ref):
    try:
        natures = natures_ref.stream()
        nature_list = [nature.id for nature in natures]
        if nature_list:
            return random.choice(nature_list)
        raise ValueError("Não há naturezas disponíveis no banco de dados.")
    except Exception as e:
        print(f"Erro ao acessar o Firestore: {e}")
        raise


def get_stat_multipliers():
    return fetch_stat_multipliers()
