"""Confere, por escuta repetida, os preços falados nos anúncios da Virada."""
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, "src")
from gerar_audio import sintetizar  # noqa: E402
from google import genai
from google.genai import types

P = Path("amostras")
c = genai.Client()
MV = ("Atenção!!! O sorteio da Mega da virada está chegando e tem prêmio estimado em um bilhão de reais.  Nossos bolões são a partir de "
      "{} e cinquenta{}. Temos bolão com até 15 dezenas. O prazo para apostar vai até o dia trinta e um de dezembro. Garanta a sua cota com nossos atendentes e boa sorte!!!")
gerar = {
    "mv-original2": MV.format("13", ""),
    "mv-extenso1": MV.format("treze reais", " centavos"),
    "mv-extenso2": MV.format("treze reais", " centavos"),
}


def ouvir(nome, modelo):
    try:
        r = c.models.generate_content(model=modelo, contents=[
            types.Part.from_bytes(data=(P / f"{nome}.mp3").read_bytes(), mime_type="audio/mp3"),
            "Liste, na ordem, cada preço ou valor em dinheiro falado neste áudio, escrito por extenso exatamente como se ouve "
            "(não corrija). Se houver dúvida entre palavras, diga quais. Só a lista, separada por ponto e vírgula."])
        return f"PRECO {nome} [{modelo}]: " + re.sub(r"\s+", " ", r.text or "")
    except Exception as e:
        return f"PRECO {nome} [{modelo}]: ERRO {str(e)[:150]}"


with ThreadPoolExecutor(3) as ex:
    list(ex.map(lambda i: sintetizar(i[1], P / f"{i[0]}.mp3"), gerar.items()))
    t = [ex.submit(ouvir, n, "gemini-3.8-flash") for n in ["mega-virada", "virada27", *gerar] for _ in range(3)]
    for f in t:
        print(f.result())
