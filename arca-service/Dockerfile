# syntax=docker/dockerfile:1

# ---- build stage: TypeScript -> dist/ ----
FROM node:22-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY tsconfig.json ./
COPY src ./src
RUN npm run build

# ---- runtime stage: deps + dist only ----
FROM node:22-alpine
WORKDIR /app
ENV NODE_ENV=production
COPY package.json package-lock.json ./
RUN npm ci --omit=dev && npm cache clean --force
COPY --from=build /app/dist ./dist
# Runs as root inside the container by default; node user is non-root but the
# image has no writable volume needs, keep the official default for simplicity.
USER node
EXPOSE 8000
CMD ["node", "dist/server.js"]