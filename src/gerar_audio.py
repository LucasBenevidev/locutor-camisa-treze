"""Converte um texto aprovado em mp3 usando as vozes do Gemini (Puck, masculina; Laomedeia, feminina)."""
import argparse
import base64
import html
import re
import subprocess
import sys
import time
import unicodedata
from pathlib import Path

import imageio_ffmpeg
from google import genai

MODELO = "gemini-3.8-flash-tts"
VOZES = {"Masculina": "Puck", "Feminina": "Laomedeia"}
VOZ_PADRAO = "Masculina"
ESTILO = (
    "Locutor brasileiro de propaganda de varejo no rádio, muito animado, caloroso e sorridente. "
    "Português do Brasil. Ritmo vivo, com entonação bem variada. Ênfase forte no nome Loteria Camisa Treze, "
    "nos prêmios, em bolões e em sonhos. Final emocionante e confiante."
)
LIMITE_CARACTERES = 3000
TENTATIVAS = 4
# Mesmo volume da vinheta do player, para a loja não precisar mexer no amplificador.
VOLUME_LUFS = -24
# Fora desta faixa de caracteres por segundo, o áudio provavelmente veio cortado ou com trechos a mais.
RITMO_MINIMO, RITMO_MAXIMO = 7, 28

PAUSA = re.compile(r"<break\b([^>]*)>", re.IGNORECASE)
TAG = re.compile(r"</?[a-zA-Z][^>]*>")


def normalizar_voz(valor):
    """Devolve 'Masculina' ou 'Feminina'. Em branco vale a voz padrão."""
    texto = unicodedata.normalize("NFKC", valor or "").strip().capitalize()
    if not texto:
        return VOZ_PADRAO
    if texto not in VOZES:
        raise ValueError(f"a voz '{valor}' não existe. Escolha Masculina ou Feminina na coluna Voz")
    return texto


def _converter_pausa(achado):
    tempo = re.search(r"time\s*=\s*[\"']?\s*([\d.]+)\s*(ms|s)", achado.group(1), re.IGNORECASE)
    segundos = 0.0
    if tempo:
        segundos = float(tempo.group(1)) / (1000 if tempo.group(2).lower() == "ms" else 1)
    return "\x00long pause\x01" if segundos >= 1 else "\x00short pause\x01"


def preparar(texto):
    """Troca <break> pelas pausas do Gemini e retira as demais tags, que seriam lidas em voz alta."""
    texto = html.unescape(TAG.sub("", PAUSA.sub(_converter_pausa, texto)))
    return re.sub(r"[ \t]+", " ", texto).replace("\x00", "<").replace("\x01", ">").strip()


def _pedir_audio(cliente, texto, voz):
    resposta = cliente.interactions.create(
        model=MODELO,
        input=[{"type": "user_input", "content": [{
            "type": "text",
            "text": texto,
            "annotations": [{"type": "speech_metadata", "style": ESTILO}],
        }]}],
        response_format={"type": "audio"},
        generation_config={"speech_config": [{"voice": VOZES[voz]}]},
    )
    if not resposta.output_audio or not resposta.output_audio.data:
        raise RuntimeError("o Gemini não devolveu áudio")
    return base64.b64decode(resposta.output_audio.data)


def _converter_mp3(wav, destino):
    """Grava o mp3 no volume padrão e devolve a duração em segundos."""
    comando = [
        imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-hide_banner", "-i", "pipe:0",
        "-af", f"loudnorm=I={VOLUME_LUFS}:TP=-1.5", "-ar", "44100", "-ac", "1", "-b:a", "128k", str(destino),
    ]
    processo = subprocess.run(comando, input=wav, capture_output=True)
    if processo.returncode:
        raise RuntimeError("falha ao converter para mp3: " + processo.stderr.decode("utf-8", "replace")[-300:])
    return destino.stat().st_size * 8 / 128000


def _vale_repetir(erro):
    codigo = getattr(erro, "code", None) or getattr(erro, "status_code", None)
    return not isinstance(codigo, int) or codigo == 429 or codigo >= 500


def sintetizar(texto: str, destino: Path, voz: str = VOZ_PADRAO) -> Path:
    voz = normalizar_voz(voz)
    texto = preparar(texto)
    falado = TAG.sub("", texto).strip()
    if not falado:
        raise ValueError("O texto está vazio.")
    if len(falado) > LIMITE_CARACTERES:
        raise ValueError(f"O texto tem {len(falado)} caracteres; o limite é {LIMITE_CARACTERES}.")

    destino.parent.mkdir(parents=True, exist_ok=True)
    cliente = genai.Client(http_options={"api_version": "v1beta"})
    for tentativa in range(1, TENTATIVAS + 1):
        try:
            segundos = _converter_mp3(_pedir_audio(cliente, texto, voz), destino)
            ritmo = len(falado) / max(segundos, 0.1)
            # Textos muito curtos ou com pausas têm ritmo irregular; neles a conferência não se aplica.
            if len(falado) >= 100 and "<" not in texto and not RITMO_MINIMO <= ritmo <= RITMO_MAXIMO:
                raise RuntimeError(f"áudio com duração suspeita ({segundos:.0f} s para {len(falado)} caracteres)")
            return destino
        except Exception as erro:
            destino.unlink(missing_ok=True)
            if tentativa == TENTATIVAS or not _vale_repetir(erro):
                raise
            time.sleep(10 * tentativa)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    origem = ap.add_mutually_exclusive_group(required=True)
    origem.add_argument("texto", nargs="?", help="Texto a ser falado.")
    origem.add_argument("--arquivo", type=Path, help="Arquivo .txt (UTF-8) com o texto.")
    ap.add_argument("--voz", choices=list(VOZES), default=VOZ_PADRAO)
    ap.add_argument("-o", "--saida", type=Path, default=Path("saida/teste.mp3"))
    args = ap.parse_args()

    texto = args.arquivo.read_text(encoding="utf-8") if args.arquivo else args.texto
    try:
        caminho = sintetizar(texto, args.saida, args.voz)
    except ValueError as erro:
        sys.exit(f"Erro: {erro}")
    print(f"Áudio gerado: {caminho} ({caminho.stat().st_size / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
