# SUPERVISOR PROPOSED SOLUTION — NOT STUDENT EVIDENCE
# Spark 3.5.6 + pustaka Python yang diimpor src/generate_layouts.py dan src/common.py.
# Digest citra dasar diambil dari acuan/m7a/logs/images-build.log.
FROM apache/spark:3.5.6-scala2.12-java17-python3-ubuntu@sha256:702d82ecea50c6f8344d3df753ba26f05ffd9d1d052e180fed9c3d6c04f77730
USER root
RUN pip3 install --no-cache-dir boto3==1.35.99 requests==2.32.3 pyyaml==6.0.2 pyarrow==17.0.0 pandas==2.2.3 numpy==1.26.4
# pyspark tidak dipasang lewat pip. Yang dipakai adalah salinan di /opt/spark/python,
# agar versinya sama persis dengan JVM Spark di citra ini.
ENV PYTHONPATH=/opt/spark/python:/opt/spark/python/lib/py4j-0.10.9.7-src.zip
