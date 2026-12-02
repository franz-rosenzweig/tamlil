# Tamlil's GPU helper. Built by deploy.sh, which puts Tamlil's transcribe.py and config.py in tamlil/.
# The same faster-whisper, CTranslate2 and PyAV as the worker's image, plus NVIDIA's CUDA libraries
# from pip; the card's driver comes from the host through the NVIDIA container toolkit (--gpus all).
FROM python:3.12-slim-bookworm

RUN pip install --no-cache-dir faster-whisper==1.2.1 ctranslate2==4.8.5 av==15.1.0 numpy \
        nvidia-cublas-cu12 "nvidia-cudnn-cu12==9.*"
ENV LD_LIBRARY_PATH=/usr/local/lib/python3.12/site-packages/nvidia/cublas/lib:/usr/local/lib/python3.12/site-packages/nvidia/cudnn/lib \
    PYTHONUNBUFFERED=1 HF_HOME=/models TAMLIL_DATA=/tmp/tamlil \
    WHISPER_DEVICE=cuda WHISPER_COMPUTE=int8 WHISPER_THREADS=4

WORKDIR /srv
COPY tamlil ./tamlil
COPY server.py .
USER 1000:1000
EXPOSE 8765
CMD ["python", "server.py"]
