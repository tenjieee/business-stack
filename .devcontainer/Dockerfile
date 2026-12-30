# Dev Container: n8n Business Engine
# Codespaces mein n8n pre-install hoke aata hai, start sirf hota hai
FROM node:22-bookworm-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates curl git && rm -rf /var/lib/apt/lists/*

# n8n global install — image build ke time (roz install nahi hoga)
RUN npm install -g n8n --no-fund --no-audit

# Data directory (codespace disk pe persist hota hai — SQLite yahin)
ENV N8N_USER_FOLDER=/home/node/.n8n
RUN mkdir -p /home/node/.n8n && chown -R node:node /home/node/.n8n

USER node
WORKDIR /home/node

EXPOSE 5678

CMD ["n8n", "start"]
