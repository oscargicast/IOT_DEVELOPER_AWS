FROM python:3.13-slim

WORKDIR /srv

# Sin esto, cuando no hay terminal (en segundo plano, o redirigiendo la
# salida) Python acumula lo que imprime y lo suelta tarde o nunca: la
# placa parece muda aunque esté funcionando.
ENV PYTHONUNBUFFERED=1

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

CMD ["python", "fabrica.py", "lista"]
