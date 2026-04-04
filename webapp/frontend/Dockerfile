# AgentLens Frontend — Local Development
# Runs Vite dev server with hot module replacement (HMR).
# Source code is bind-mounted via docker-compose, so edits appear instantly.

FROM node:22-slim

WORKDIR /app

# Install dependencies through company JFrog registry.
# .npmrc has the registry URL; JFROG_NPM_TOKEN is passed from .env via docker-compose.
ARG JFROG_NPM_TOKEN
COPY package*.json .npmrc ./
RUN npm config set //artifacts.platform.q4inc.com/artifactory/api/npm/npm-capital-connect-platform-virtual/:_authToken ${JFROG_NPM_TOKEN} \
    && npm install

EXPOSE 3000

CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0"]
