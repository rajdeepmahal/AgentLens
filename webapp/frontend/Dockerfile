# AgentLens Frontend — Local Development
# Runs Vite dev server with hot module replacement (HMR).
# Source code is bind-mounted via docker-compose, so edits appear instantly.

FROM node:20-slim

WORKDIR /app

# Install dependencies first (cached unless package*.json changes)
COPY package*.json .

# Mount the host's .npmrc as a build secret to route installs through
# the company JFrog registry (security scanning). NOT baked into the image.
RUN --mount=type=secret,id=npmrc,target=/root/.npmrc npm install

EXPOSE 3000

CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0"]
