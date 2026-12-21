FROM node:24-bookworm-slim AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY index.html tsconfig.json vite.config.ts playwright.config.ts ./
COPY src ./src
COPY public ./public
COPY e2e ./e2e
RUN npm run build

# Serve the compiled React app in an unprivileged Nginx container.
FROM nginxinc/nginx-unprivileged:1.28-alpine
COPY --from=build /app/dist/ /usr/share/nginx/html/
COPY nginx.conf.template /etc/nginx/templates/default.conf.template

# Set the backend origin at deployment time. The same image works for any server.
ENV PORT=8080 \
    PLANNER_SERVER=http://host.docker.internal:8000 \
    NGINX_ENTRYPOINT_LOCAL_RESOLVERS=1 \
    NGINX_ENVSUBST_FILTER="^(PORT|PLANNER_SERVER|NGINX_LOCAL_RESOLVERS)$"
EXPOSE 8080
HEALTHCHECK --interval=15s --timeout=5s --start-period=10s \
    CMD wget -q -O /dev/null "http://127.0.0.1:$PORT/" || exit 1
