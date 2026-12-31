# Toscana Pastry

Herramienta de gestión de una pastelería: panel de administración y portal para revendedores y clientes.

Documentación: [mapa del proyecto](docs/README.md). Los agentes empiezan por [`AGENTS.md`](AGENTS.md).

## Tech Stack
- **Backend:** FastAPI (Python)
- **Frontend:** Vite + TanStack Router (React 19, TypeScript)
- **Database:** PostgreSQL
- **Architecture:** Domain-Driven Design
## Base de datos local

`docker compose up -d db` levanta Postgres solo en `127.0.0.1:5432` (no queda accesible desde la red).

1. Copiá `.env.example` a `.env` en la raíz y completá `POSTGRES_PASSWORD` (y `ARCA_SERVICE_TOKEN`). Sin `POSTGRES_PASSWORD` el compose no arranca.
2. La suite (`TEST_DATABASE_URL`) y el e2e usan `password` por defecto. Si elegís otra password, exportá `TEST_DATABASE_URL` con la nueva.

Si el volumen `pgdata` ya estaba inicializado, cambiar `POSTGRES_PASSWORD` no cambia la password guardada en la base. Hay dos caminos:

- Cambiarla a mano, sin perder datos:

  ```bash
  docker compose exec db psql -U postgres -c "ALTER USER postgres PASSWORD 'la-nueva-password'"
  ```

- Recrear el volumen (borra todos los datos locales):

  ```bash
  docker compose down -v && docker compose up -d db
  ```
