# Course Studio: one image for the web service and the build worker (compose.yaml picks the command).
# Build from the repository root:  docker build -f modules/studio/Dockerfile .
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY modules/studio/studio ./studio

# Not root: the services need no privileges.
RUN useradd --system --no-create-home studio
USER studio

EXPOSE 8000
CMD ["uvicorn", "studio.web:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
