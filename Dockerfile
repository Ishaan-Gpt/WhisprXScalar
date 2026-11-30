FROM node:22-alpine
WORKDIR /srv
COPY library ./library
COPY app ./app
ENV PORT=3000
EXPOSE 3000
CMD ["node", "app/server.mjs"]
