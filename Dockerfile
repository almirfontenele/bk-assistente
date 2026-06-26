# Multi-stage build para otimizar tamanho da imagem

# Stage 1: Build
FROM node:20-alpine AS builder

WORKDIR /app

# Instalar dependências do sistema
RUN apk add --no-cache python3 make g++

# Copiar arquivos de dependência
COPY package*.json ./
COPY tsconfig.json ./

# Instalar dependências
RUN npm ci

# Copiar código fonte
COPY src ./src
COPY functions ./functions

# Build TypeScript
RUN npm run build

# Stage 2: Runtime
FROM node:20-alpine

WORKDIR /app

# Criar user não-root
RUN addgroup -g 1000 nodejs && adduser -S nodejs -u 1000

# Copiar apenas o necessário do builder
COPY --from=builder --chown=nodejs:nodejs /app/node_modules ./node_modules
COPY --from=builder --chown=nodejs:nodejs /app/dist ./dist
COPY --from=builder --chown=nodejs:nodejs /app/package*.json ./

# Instalar dumb-init para repassar sinais corretamente
RUN apk add --no-cache dumb-init

# Definir user
USER nodejs

# Health check
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD node -e "require('http').get('http://localhost:3000/health', (r) => {if (r.statusCode !== 200) throw new Error(r.statusCode)})"

# Labels de metadados
LABEL org.opencontainers.image.title="BV Assistente API"
LABEL org.opencontainers.image.description="API do Assistente de IA para Desenvolvedores BV"
LABEL org.opencontainers.image.version="1.0.0"
LABEL org.opencontainers.image.vendor="BV"

# Entrypoint
ENTRYPOINT ["/sbin/dumb-init", "--"]

# Comando
CMD ["node", "dist/main.js"]

# Expor port
EXPOSE 3000
