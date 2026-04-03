# AgentLens Frontend — Local Development
# Runs Vite dev server with hot module replacement (HMR).
# Source code is bind-mounted via docker-compose, so edits appear instantly.

FROM node:20-slim

WORKDIR /app

# Install dependencies — .npmrc routes installs through company JFrog registry.
# JFrog npm allows anonymous reads, so no auth token needed.
COPY package*.json .npmrc ./
RUN npm install

EXPOSE 3000

CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0"]
