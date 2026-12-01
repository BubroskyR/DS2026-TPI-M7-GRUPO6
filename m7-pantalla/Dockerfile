# La pantalla del cliente (RNF-15). Primero se construye con Node, como
# `npm run build` del ejemplo de la cátedra, y después nginx sirve los archivos.

FROM node:22.21.1-alpine AS construccion
WORKDIR /pantalla
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY public ./public
COPY src ./src
# Dónde están Keycloak y M7 vistos desde el navegador de la persona. Quedan
# escritos en la pantalla al construirla (variables REACT_APP_* de src/config.js).
ARG REACT_APP_KEYCLOAK_URL=http://localhost:8080/
ARG REACT_APP_KEYCLOAK_REALM=ds-2026-realm
ARG REACT_APP_KEYCLOAK_CLIENT_ID=m7-pantalla
ARG REACT_APP_M7_URL=http://localhost:8000
RUN npm run build

FROM nginx:1.28.0-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=construccion /pantalla/build /usr/share/nginx/html
