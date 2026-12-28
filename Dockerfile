FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY agents agents
COPY examples examples

# Run without administrator rights
USER nobody
EXPOSE 8100
CMD ["uvicorn", "agents.web:app", "--host", "0.0.0.0", "--port", "8100"]
