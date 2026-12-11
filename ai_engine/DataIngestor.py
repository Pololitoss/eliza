"""Récupère un repo GitHub, analyse sa structure et génère un JSON pour l'IA.

Pipeline:
1. Récupération du repo : Télécharge le repo en ZIP et l'extrait localement.
2. Construction de l'arborescence : Parcourt les fichiers et dossiers, en ignorant les éléments non pertinents.
3. Analyse des fichiers : Pour les fichiers code, extrait les éléments clés (classes, fonctions, titres, etc.) pour fournir un aperçu rapide à l'IA.
"""


import sys
import json
import urllib.request
import zipfile
import os
import shutil
import ast
import re

IGNORE_DIRS = {'.git', '__pycache__', 'node_modules', 'venv', 'env', '.vscode', '.idea', 'build', 'dist'}
IGNORE_EXTS = {'.png', '.jpg', '.jpeg', '.gif', '.pdf', '.zip', '.tar', '.gz', '.exe', '.dll', '.so', '.o', '.pyc'}

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT_DIR = os.path.dirname(BASE_DIR)
DEFAULT_EXTRACT_DIR = os.path.join(BASE_DIR, "dossier_destination")
DEFAULT_OUTPUT_DIR = os.path.join(REPO_ROOT_DIR, "backend", "app", "json")
DEFAULT_ZIP_PATH = os.path.join(BASE_DIR, "repo.zip")


def _repo_name_from_url(repo_url):
    """Extrait le nom du repo à partir de l'URL, en supprimant les éventuels suffixes comme '.git' et les barres obliques finales.

    Args:
        repo_url (str): L'URL du repository GitHub.
    Returns:
        str: Le nom du repository extrait de l'URL.
    """
    clean_url = repo_url.rstrip('/').replace('.git', '')
    repo_name = clean_url.split('/')[-1]
    return repo_name or "repository"


def recup_repo(url, extract_to=DEFAULT_EXTRACT_DIR, zip_path=DEFAULT_ZIP_PATH):
    """
    Récupère un repo GitHub et l'extrait dans un dossier spécifié.
    Args:
        url (str): L'URL du repository GitHub.
        extract_to (str): Le chemin du dossier où extraire le contenu du repo.
        zip_path (str): Le chemin temporaire pour stocker le fichier ZIP téléchargé.
    Returns:
        None
    """
    clean_url = url.rstrip('/')

    
    if os.path.exists(extract_to):
        shutil.rmtree(extract_to, ignore_errors=True)

    
    try:
        repo_zip_url = f"{clean_url}/archive/refs/heads/main.zip"
        urllib.request.urlretrieve(repo_zip_url, zip_path)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            repo_zip_url = f"{clean_url}/archive/refs/heads/master.zip"
            urllib.request.urlretrieve(repo_zip_url, zip_path)
        else:
            raise e

    with zipfile.ZipFile(zip_path, 'r') as zip_ref:
        zip_ref.extractall(extract_to)

    os.remove(zip_path)

def extraire_structure(content, ext):
    """
    Extrait les éléments clés d'un fichier en fonction de son extension pour fournir un aperçu rapide à l'IA.
    Args:
        content (str): Le contenu du fichier à analyser.
        ext (str): L'extension du fichier.
    Returns:
        str: Les éléments clés extraits du fichier.
    """
    # Python
    if ext.lower() == '.py':
        try:
            tree = ast.parse(content)
            elements = []
            for node in tree.body:
                if isinstance(node, ast.ClassDef):
                    elements.append(f"Classe: {node.name}")
                elif isinstance(node, ast.FunctionDef):
                    elements.append(f"Fonction: {node.name}")
            
            if elements:
                return " | ".join(elements)
            return "<Script Python (pas de classe/fonction)>"
        except SyntaxError:
            pass
            
    # HTML
    elif ext.lower() in {'.html', '.htm'}:
        mots_cles = []
        title_match = re.search(r'<title>(.*?)</title>', content, re.IGNORECASE)
        if title_match:
            mots_cles.append(f"Titre: {title_match.group(1)}")
        
        h1_matches = re.findall(r'<h1[^>]*>(.*?)</h1>', content, re.IGNORECASE)
        if h1_matches:
            mots_cles.append("H1: " + ", ".join(h1_matches[:3])) # Limite à 3
            
        if mots_cles:
            return " | ".join(mots_cles)
        return "<Fichier HTML (sans titre ni H1)>"

    # CSS
    elif ext.lower() == '.css':
        
        selectors = re.findall(r'^[ \t]*([.#][a-zA-Z0-9_-]+)[ \t]*\{', content, re.MULTILINE)
        if selectors:
            return "Sélecteurs principaux : " + ", ".join(selectors[:10]) 
        return "<Fichier CSS>"

    # JSON
    elif ext.lower() == '.json':
        try:
            data = json.loads(content)
            if isinstance(data, dict):
                return "Clés principales : " + ", ".join(list(data.keys())[:10])
            elif isinstance(data, list):
                return f"<Liste JSON de {len(data)} éléments>"
        except json.JSONDecodeError:
            return "<Fichier JSON invalide>"

    # (Java, C#, JS, TS, Go, Rust, Ruby, PHP, etc.)
    pattern = re.compile(
        r'^\s*(?:public\s+|private\s+|protected\s+|static\s+|export\s+|async\s+)*'
        r'(?:class|def|function|func|fn|struct|interface|trait|module|enum|type|namespace)\s+([a-zA-Z0-9_]+)', 
        re.MULTILINE
    )
    matches = pattern.findall(content)
    if matches:
        elements_uniques = list(dict.fromkeys(matches))
        return "Éléments clés : " + ", ".join(elements_uniques[:15]) 
        
    # .md, .txt, scripts bash simples, C/C++
    lignes = [l.strip() for l in content.split('\n') if l.strip()][:2]
    if lignes:
        return "Aperçu : " + " | ".join(lignes)
        
    return "<Fichier vide ou illisible>"


def analyse_fichiers(fichier):
    """
    Analyse un fichier et extrait ses éléments clés.

    Args:
        fichier (str): Chemin vers le fichier à analyser
    Returns:
        str: Les éléments clés extraits du fichier
    """
    _, ext = os.path.splitext(fichier)
    if ext.lower() in IGNORE_EXTS:
        return "<Fichier ignoré : binaire ou extension non pertinente>"

    try:
        with open(fichier, 'r', encoding='utf-8') as f:
            content = f.read()
            
        return extraire_structure(content, ext)

    except UnicodeDecodeError:
        return "<Erreur de lecture : encodage non supporté ou fichier binaire>"


def construire_arborescence(chemin="./dossier_destination", repo_url="", dossier_racine="./dossier_destination"):
    """
    Construit une arborescence de fichiers à partir d'un chemin donné.

    Args:
        chemin (str): Le chemin du dossier à parcourir.
        repo_url (str): L'URL du repository GitHub pour construire les liens.
        dossier_racine (str): Le chemin du dossier racine pour calculer les chemins relatifs.
    Returns:
        dict: Une arborescence représentant la structure des fichiers et dossiers, avec les analyses et les liens GitHub pour les fichiers.
    """
    dict_arborescence = {}
    
    if not os.path.exists(chemin):
        return dict_arborescence
        
    contenu = os.listdir(chemin)
    for item in contenu:
        # On ignore les dossiers lourds ou inutiles pour l'IA
        if item in IGNORE_DIRS:
            continue
            
        chemin_complet = os.path.join(chemin, item)
        
        # Logique pour construire le lien GitHub
        chemin_relatif = os.path.relpath(chemin_complet, dossier_racine)
        parties = chemin_relatif.replace('\\', '/').split('/')
        github_link = ""
        # parties[0] contiendra le dossier principal du zip, ex: "LeNomDuRepo-main"
        if len(parties) > 1 and repo_url:
            # On reforme le chemin de fichier (sans le dossier principal du zip)
            vrai_chemin = "/".join(parties[1:])
            # On suppose que link par défaut utilise la branche main
            github_link = f"{repo_url.rstrip('/')}/blob/main/{vrai_chemin}"
            
        if os.path.isdir(chemin_complet):
            dict_arborescence[item] = construire_arborescence(chemin_complet, repo_url, dossier_racine)
        else:
            dict_arborescence[item] = {
                "analyse": analyse_fichiers(chemin_complet),
                "url": github_link
            }
            
    return dict_arborescence


def compter_fichiers_analyses(node):
    """
    Compte le nombre de fichiers analysés dans l'arborescence.
        Args:node(dict or list): Un nœud de l'arborescence, qui peut être un dictionnaire (pour les dossiers) ou une liste (pour les fichiers).
    Returns:
        int: Le nombre de fichiers analysés.
    """
    if isinstance(node, dict):
        if "analyse" in node and "url" in node:
            return 1
        return sum(compter_fichiers_analyses(value) for value in node.values())
    if isinstance(node, list):
        return sum(compter_fichiers_analyses(item) for item in node)
    return 0


def ingest_repository(
    repo_url,
    extract_to=DEFAULT_EXTRACT_DIR,
    output_dir=DEFAULT_OUTPUT_DIR,
    zip_path=DEFAULT_ZIP_PATH,
):
    """
    Crée une arborescence de fichiers à partir d'un repository GitHub, en analysant les fichiers pour extraire les éléments clés, et génère un JSON structuré pour l'IA.
    Args:
        repo_url (str): L'URL du repository GitHub.
        extract_to (str): Le chemin où extraire les fichiers.
        output_dir (str): Le chemin du dossier de sortie.
        zip_path (str): Le chemin du fichier zip à extraire.
    Returns:
        dict: Les données finales structurées.
    """
    if not repo_url or not isinstance(repo_url, str):
        raise ValueError("Aucune URL fournie.")

    normalized_url = repo_url.strip()
    try:
        recup_repo(normalized_url, extract_to=extract_to, zip_path=zip_path)

        arborescence = construire_arborescence(extract_to, normalized_url, extract_to)
        repo_name = _repo_name_from_url(normalized_url)

        os.makedirs(output_dir, exist_ok=True)
        json_filename = os.path.join(output_dir, f"{repo_name}.json")

        donnees_finales = {
            "repository_url": normalized_url,
            "arborescence": arborescence,
            "file_count": compter_fichiers_analyses(arborescence),
            "json_path": os.path.abspath(json_filename),
        }

        with open(json_filename, 'w', encoding='utf-8') as f:
            json.dump(donnees_finales, f, ensure_ascii=False, indent=4)

        return donnees_finales
    finally:
        if os.path.exists(extract_to):
            shutil.rmtree(extract_to, ignore_errors=True)
        if os.path.exists(zip_path):
            os.remove(zip_path)

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(json.dumps({"error": "Aucune URL fournie."}))
        sys.exit(1)
        
    repo_url = sys.argv[1]

    try:
        donnees_finales = ingest_repository(repo_url)
        print(json.dumps(donnees_finales, ensure_ascii=False))
    except Exception as e:
        print(json.dumps({"error": str(e), "message": "Erreur lors du traitement du repo."}))
        sys.exit(1)
