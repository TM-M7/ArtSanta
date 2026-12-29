FROM python:3.13-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 DATA_DIR=/data
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && mkdir /data && chown 10001:10001 /data
COPY app.py bot_tools.py OFL.txt ./
COPY static ./static
USER 10001:10001
EXPOSE 8000
CMD ["gunicorn","--no-control-socket","-b","0.0.0.0:8000","-w","1","--threads","2","app:app"]
