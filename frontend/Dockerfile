FROM node:22-slim

WORKDIR /app
# Run as the unprivileged "node" user that ships with the image, not root.
RUN chown node:node /app
USER node

COPY --chown=node:node package*.json ./
RUN npm ci

COPY --chown=node:node . .
ARG NEXT_PUBLIC_API_URL=http://localhost:8001
ENV NEXT_PUBLIC_API_URL=${NEXT_PUBLIC_API_URL}
RUN npm run build

EXPOSE 3002
CMD ["npm", "run", "start"]
