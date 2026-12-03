FROM python:3.12-slim

WORKDIR /mcp

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# O código específico de cada domínio (focos, espacial, estatisticas)
# é montado via volume em /mcp/ferramentas.py pelo docker-compose.yml
CMD ["python", "/mcp/ferramentas.py"]
