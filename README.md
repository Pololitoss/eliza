# Eliza, assistant technique pour depots GitHub

Donne une URL GitHub : le projet est indexe, puis un chatbot repond aux questions sur le code (RAG, modele local via Ollama) et dessine des schemas.

Projet d'ecole (Epitech, 1re annee) realise en equipe.

**Ma part** : recuperation d'un depot GitHub et generation du JSON qui decrit ses fichiers, avec leurs liens.

Ce depot contient deux applications:

- `frontend/`: application web Single Page en Next.js (React) avec une interface dashboard sombre.
- `backend/`: service FastAPI qui relie l'ingestion de depot GitHub et un flux de chat RAG style Pole 3.

## Fonctionnalites

### Frontend (Next.js)

- Champ URL + bouton `Analyser` pour ingerer un projet GitHub.
- Dashboard en ecran partage:
	- gauche: chatbot avec bulles de messages,
	- droite: panneau d'affichage dynamique.
- Integration Mermaid:
	- si un message assistant contient du code Mermaid (par exemple `graph TD`), il est rendu en diagramme visuel.
- Blocs de code avec coloration syntaxique (Prism via `react-syntax-highlighter`).
- Style visuel dark mode adapte aux usages techniques/SaaS.

### Backend (FastAPI)

- `POST /ingest`
	- accepte une URL GitHub,
	- clone le depot avec GitPython dans un dossier temporaire de session,
	- filtre les artefacts non source (`.git`, `node_modules`, images, binaires),
	- indexe les fichiers source pour la recherche.
- `POST /chat`
	- recoit la question utilisateur + `session_id`,
	- recupere les chunks de code pertinents (etape RAG),
	- genere une reponse depuis le contexte recupere,
	- peut emettre des blocs Mermaid pour les questions orientees architecture.
- Memoire de session:
	- chaque session conserve le contexte du depot actif entre les messages.
- Contraintes de securite:
	- taille max du depot clone,
	- nombre max de fichiers source,
	- volume total max de source,
	- taille max par fichier,
	- nettoyage des sessions expirees (TTL).

## Lancer le Backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
ollama pull qwen2.5-coder:3b
ollama serve
PYTHONPATH="$(pwd)/.." python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Variables d'environnement optionnelles:

- `MAX_REPO_SIZE_MB` (defaut `75`)
- `MAX_SOURCE_FILES` (defaut `2000`)
- `MAX_SOURCE_BYTES_MB` (defaut `30`)
- `MAX_SINGLE_FILE_MB` (defaut `3`)
- `SESSION_TTL_MINUTES` (defaut `180`)
- `RAG_TOP_K` (defaut `3`)
- `CORS_ORIGINS` (defaut `http://localhost:3000,http://127.0.0.1:3000`)
- `OLLAMA_BASE_URL` (defaut `http://127.0.0.1:11434`)
- `OLLAMA_MODEL` (defaut `qwen2.5-coder:3b`)
- `OLLAMA_TIMEOUT_SECONDS` (defaut `120`)
- `OLLAMA_TEMPERATURE` (defaut `0.5`)

## Lancer le Frontend

```bash
cd frontend
npm install
NEXT_PUBLIC_API_URL=http://localhost:8000 npm run dev
```

Ouvrir `http://localhost:3000`.

## Contrats API

### `POST /ingest`

Requete:

```json
{
	"github_url": "https://github.com/owner/repo",
	"session_id": null
}
```

Reponse:

```json
{
	"session_id": "uuid",
	"github_url": "https://github.com/owner/repo",
	"file_count": 125,
	"total_bytes": 893412,
	"message": "Repository ingested successfully"
}
```
