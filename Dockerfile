FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 AGENTLENS_DATA=/var/lib/agentlens
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --uid 10001 --create-home agentlens
COPY . .
RUN mkdir -p /var/lib/agentlens && chown agentlens /var/lib/agentlens
USER agentlens
EXPOSE 8000
CMD ["waitress-serve","--listen=0.0.0.0:8000","console.wsgi:application"]
