"""Gera amostras do anúncio principal em várias vozes. Não lê nem altera a planilha ou o site."""
import base64
import os
import sys
import time
from pathlib import Path

import boto3
from google import genai

PASTA = Path(__file__).parent
TEXTO = (PASTA / "principal.txt").read_text(encoding="utf-8").strip()
ESTILO = (
    "Locutor brasileiro de propaganda de varejo no rádio, muito animado, caloroso e sorridente. "
    "Português do Brasil. Ritmo vivo, com entonação bem variada. Ênfase forte no nome Loteria Camisa Treze, "
    "em bolões e em sonhos. Final emocionante e confiante, com destaque em acreditar."
)


def gemini(voz):
    cliente = genai.Client(http_options={"api_version": "v1beta"})
    for tentativa in range(1, 5):
        try:
            r = cliente.interactions.create(
                model="gemini-3.8-flash-tts",
                input=[{"type": "user_input", "content": [{
                    "type": "text", "text": TEXTO,
                    "annotations": [{"type": "speech_metadata", "style": ESTILO}],
                }]}],
                response_format={"type": "audio"},
                generation_config={"speech_config": [{"voice": voz}]},
            )
            break
        except Exception as erro:
            if tentativa == 4 or not any(c in str(erro) for c in ("429", "500", "503")):
                raise
            time.sleep(10 * tentativa)
    (PASTA / f"gemini-{voz.lower()}.wav").write_bytes(base64.b64decode(r.output_audio.data))


def polly(voz, motor):
    r = boto3.client("polly", region_name="us-east-1").synthesize_speech(
        Text=TEXTO, VoiceId=voz, Engine=motor, OutputFormat="mp3", LanguageCode="pt-BR"
    )
    (PASTA / f"polly-{motor}-{voz.lower()}.mp3").write_bytes(r["AudioStream"].read())


if sys.argv[1] == "gemini":
    cliente = genai.Client(http_options={"api_version": "v1beta"})
    modelos = list(cliente.models.list())
    print("::notice::Modelos TTS: " + ", ".join(m.name for m in modelos if "tts" in m.name))

erros = 0
tarefas = (
    [(gemini, v) for v in ("Puck", "Fenrir", "Laomedeia")]
    if sys.argv[1] == "gemini"
    else [(polly, v, "generative") for v in ("Camila", "Carolina", "Leo")] + [(polly, "Vitoria", "neural")]
)
for funcao, *args in tarefas:
    try:
        funcao(*args)
        print("ok", args)
    except Exception as erro:
        erros += 1
        print(f"::warning::{args}: {type(erro).__name__}: {str(erro)[:600]}")
sys.exit(1 if erros else 0)
