FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/tmp FLEET_DATA=/data
WORKDIR /app/server
COPY server/requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt
COPY server/app.py server/auth.py server/fleet.py server/store.py server/photos.py server/manage.py server/check_files.py ./
COPY frontend/dist/build/h5/ /app/frontend/dist/build/h5/
USER 10001:10001
EXPOSE 8080
CMD ["gunicorn","--no-control-socket","--bind","0.0.0.0:8080","--workers","1","--threads","4","--timeout","90","app:serve_app()"]
