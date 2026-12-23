"""Transcreve as amostras para conferir se o texto foi lido por inteiro."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from google import genai
from google.genai import types

cliente = genai.Client()


def conferir(arq):
    tipo = "audio/wav" if arq.suffix == ".wav" else "audio/mp3"
    try:
        r = cliente.models.generate_content(model="gemini-3.8-flash", contents=[
            types.Part.from_bytes(data=arq.read_bytes(), mime_type=tipo),
            "Transcreva este áudio literalmente, inclusive repetições, cortes e palavras a mais. Só a transcrição."])
        return f"{arq.name}: {(r.text or '').strip()}"
    except Exception as erro:
        return f"{arq.name}: ERRO {str(erro)[:300]}"


arquivos = sorted(a for a in Path(__file__).parent.iterdir() if a.suffix in (".wav", ".mp3"))
with ThreadPoolExecutor(3) as ex:
    for linha in ex.map(conferir, arquivos):
        print("TRANSCR " + linha.replace("\n", " "))
