FROM node:22-alpine
WORKDIR /srv
COPY library ./library
COPY server.mjs ./
ENV PORT=3000
EXPOSE 3000
CMD ["node", "server.mjs"]
