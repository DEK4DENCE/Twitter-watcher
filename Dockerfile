FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
ENV FLASK_APP=webapp.py
CMD ["sh", "-c", "python main.py & python webapp.py"]
