# Industrial Twin Engine — Self-Contained Python + Java 21 Runtime Image
# Includes OpenJDK 21 JRE so both HermiT and Pellet OWL 2 DL reasoners run natively in Docker.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

# Install OpenJDK 21 headless (required by owlready2's HermiT & Pellet reasoner JARs)
RUN apt-get update && \
    apt-get install -y --no-install-recommends openjdk-21-jre-headless curl && \
    rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Layer 1: Install Python build tools & dependencies first so Docker caches this layer
COPY requirements.txt ./
RUN pip install --no-cache-dir --upgrade pip setuptools wheel && \
    pip install --no-cache-dir -r requirements.txt

# Layer 2: Copy package metadata & source strictly from industrial_twin_engine/
COPY pyproject.toml README.md ./
COPY .streamlit ./.streamlit
COPY ontologies ./ontologies
COPY shapes ./shapes
COPY samples ./samples
COPY src ./src
COPY streamlit_app ./streamlit_app

RUN pip install --no-cache-dir -e . --no-deps --no-build-isolation && \
    mkdir -p /app/.runtime /app/ontologies/instances

EXPOSE 8000 8501

HEALTHCHECK --interval=15s --timeout=5s --start-period=10s --retries=3 \
    CMD curl -fsS http://127.0.0.1:8000/api/health || exit 1

CMD ["uvicorn", "industrial_twin_engine.api.app:app", "--host", "0.0.0.0", "--port", "8000"]
