FROM python:3.13-alpine
RUN apk add --no-cache poppler-utils
WORKDIR /app
COPY pdftojob pdftojob
RUN adduser -D -u 1000 app && mkdir /data && chown app /data
USER app
EXPOSE 8080
ENTRYPOINT ["python", "-m", "pdftojob", "--config", "/data/config.toml", "--db", "/data/jobs.db"]
CMD ["serve", "--host", "0.0.0.0"]
