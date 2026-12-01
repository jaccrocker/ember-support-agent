FROM python:3.12-slim
RUN useradd --system --uid 10001 ember
WORKDIR /app
COPY ember_agent ./ember_agent
COPY seeds ./seeds
USER ember
EXPOSE 8765
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s \
  CMD python -c "import urllib.request as u; u.urlopen('http://127.0.0.1:8765/healthz', timeout=3)" || exit 1
CMD ["python", "-m", "ember_agent", "serve", "--host", "0.0.0.0", "--port", "8765"]
