# SUPERVISOR PROPOSED SOLUTION — NOT STUDENT EVIDENCE
# Klien uji dan analisis (Python 3.11).
# Citra dasar dikunci dengan digest dari snapshot T2 run acuan m7a. Pustaka langsung
# dipatok di requirements-client.txt, pustaka turunannya di constraints-client.txt
# (hasil `pip freeze` pada snapshot yang sama).
FROM python:3.11-slim@sha256:07d4824036af339fa1b6ef769cc99d9c10a141769538b52b3b597c84f7a7b535
COPY requirements-client.txt constraints-client.txt /tmp/
RUN pip install --no-cache-dir -r /tmp/requirements-client.txt -c /tmp/constraints-client.txt
