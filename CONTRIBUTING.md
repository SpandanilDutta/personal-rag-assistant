# Contributing to Personal RAG Assistant

Thank you for contributing! Every Pull Request requires **maintainer review** before merging into `main`.

## Development Workflow

1. **Fork** the repository on GitHub and clone your fork locally:
   ```bash
   git clone https://github.com/<your-username>/<repo-name>.git
   cd <repo-name>
   ```
2. **Create a feature branch** from `main`:
   ```bash
   git checkout -b feat/your-feature-name
   ```
3. **Set up your local environment:**
   ```bash
   python -m venv .venv
   # Windows: .venv\Scripts\activate
   # macOS/Linux: source .venv/bin/activate
   pip install -r requirements.txt
   pip install -e . --no-deps
   ```
4. **Make small, focused changes** following the existing layered architecture:
   - `src/rag/` stays framework-agnostic (no FastAPI/UI imports; `ingest/`, `retrieval/`, `generation/` must not import from `adapters/`).
   - `src/api/` follows `controllers -> services -> repositories -> entities`.
   - `frontend/src/` follows feature-sliced components/hooks/api modules.
5. **Run all checks before pushing:**
   ```bash
   pytest -q
   cd frontend && npm ci && npm run build
   ```
6. **Open a Pull Request** targeting `main` with a clear description of what changed, why, and the test/build output you observed. A maintainer will review and approve before merge.
