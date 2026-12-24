FROM mcr.microsoft.com/playwright/python:v1.55.0-noble

WORKDIR /tests
COPY mcp_service/requirements.txt sdk.txt
COPY dev/ui/requirements.txt .
RUN python -m pip install --no-cache-dir --only-binary=:all: -r sdk.txt -r requirements.txt

COPY dev/ui/*.py ./
ENTRYPOINT ["python", "-u", "test_ui.py"]
