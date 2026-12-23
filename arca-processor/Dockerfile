# Imagen de producción minimalista (variante headless)
# Adaptada del Dockerfile original de genuinefafa/procesador-contable:
# NO se compila la SPA SvelteKit (client/build) — la UI vive en el frontend
# Chakra de toscana-pastry. El servidor expone solo /api/*.
#
# El workspace client/ queda como manifest (client/package.json) solo para
# resolver el workspace y mantener bun.lock consistente (--frozen-lockfile).

FROM oven/bun:1-alpine

WORKDIR /app

# Herramientas del sistema:
# - sqlite: CLI para inspección manual (bun:sqlite es built-in en runtime)
# - curl: descarga tessdata en build time
RUN apk add --no-cache sqlite curl

# --- DEPENDENCIAS (layer cacheado — cambia raramente) ---
# Copiar solo manifests para aprovechar cache de Docker layers.
COPY package.json bun.lock ./
COPY server/package.json ./server/
COPY client/package.json ./client/

# Instalar dependencias de producción solo del workspace server.
# bun:sqlite es built-in (sin compilación nativa).
RUN bun install --filter='./server' --production --frozen-lockfile

# --- TESSDATA (layer cacheado — cambia raramente) ---
# Descargar spa.traineddata desde tessdata_best oficial de Tesseract.
# Ubicación: /app/tessdata/ — usada por ocr-extractor.ts vía langPath absoluto.
# El archivo NO está comprimido (se pasa gzip: false a Tesseract.js).
RUN mkdir -p /app/tessdata && \
    curl -sSfL \
      "https://github.com/tesseract-ocr/tessdata_best/raw/main/spa.traineddata" \
      -o /app/tessdata/spa.traineddata

# --- CÓDIGO (cambia frecuentemente) ---
# server/ se copia completo. shared/ es necesario para imports del servidor
# vía path alias. @types/ para declaraciones locales (heic-convert).
COPY --chown=bun:bun server ./server
COPY --chown=bun:bun shared ./shared
COPY --chown=bun:bun @types ./@types

# Crear directorios de datos
RUN mkdir -p data/input data/processed data/backup && \
    chown -R bun:bun data /app/tessdata

USER bun

EXPOSE 3000

ENV NODE_ENV=production \
    PORT=3000 \
    HOST=0.0.0.0

# Healthcheck vía docker compose (ver docker-compose.yml):
# GET /api/_hono/health.

CMD ["bun", "server/http/server.ts"]
