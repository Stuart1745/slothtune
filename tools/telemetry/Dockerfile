# Sloth Tune's log drop (main.py): the standard library only, so nothing to install.
FROM python:3.12-slim
WORKDIR /app
COPY main.py .
ENV PYTHONUNBUFFERED=1
USER nobody
CMD ["python", "main.py"]
