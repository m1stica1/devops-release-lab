FROM python:3.12.16-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
COPY app.py release.json ./
USER 10001:10001
EXPOSE 8080
CMD ["python", "app.py", "--host", "0.0.0.0"]
