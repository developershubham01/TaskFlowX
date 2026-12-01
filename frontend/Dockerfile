FROM node:24-alpine@sha256:da569d43a16b0fb87cfd57abdbf55e8bf7175a19683ebca4328bbddb68061a4c AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM nginxinc/nginx-unprivileged:stable-alpine@sha256:f5116ed4606f3eb015dd4a8e28cb9b351476dc0ad4bc6e9f93b19cec130cdf03
LABEL org.opencontainers.image.title="taskflowx-frontend" \
      org.opencontainers.image.description="TaskFlowX React 19 SPA and Nginx reverse proxy" \
      org.opencontainers.image.version="0.3.0"
USER 0
RUN apk update && apk upgrade --no-cache && rm -rf /var/cache/apk/*
USER 101
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
STOPSIGNAL SIGQUIT
EXPOSE 8080
