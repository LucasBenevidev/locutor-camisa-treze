"""Constrói o site com os áudios aprovados e atualiza o status na planilha.

construir: gera site/ (mp3 + manifest.json) a partir das linhas Aprovado/Publicado ainda válidas.
marcar:    depois da publicação, muda Aprovado para Publicado e arquiva o que venceu.

A planilha é a fonte da verdade; o site publicado funciona como cache dos mp3 já gerados.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import time
import unicodedata
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from gerar_audio import ESTILO, MODELO, VOZES, normalizar_voz, sintetizar
from planilha import abrir_aba, atualizar_linha, ler_linhas, ler_voz

FUSO = ZoneInfo("America/Sao_Paulo")
URL_PAGES = os.getenv("PAGES_URL", "https://lucasbenevidev.github.io/locutor-camisa-treze").rstrip("/")
SITE = Path("site")
ESTADO = Path("estado/estado.json")
ID_VALIDO = re.compile(r"^[A-Za-z0-9_-]+$")

PAGINA_INICIAL = """<!doctype html>
<html lang="pt-BR"><meta charset="utf-8"><title>Locutor Camisa Treze</title>
<p>Locutor Camisa Treze. Os áudios ficam em <a href="manifest.json">manifest.json</a>.</p></html>
"""


def hash_texto(texto):
    return hashlib.sha1(texto.strip().encode("utf-8")).hexdigest()[:12]


def hash_audio(texto, voz):
    """Identifica o áudio: muda com o texto, a voz, o modelo ou o estilo, e então o mp3 é refeito."""
    return hash_texto("\n".join([MODELO, VOZES[voz], ESTILO, texto.strip()]))


def ler_data(texto, padrao):
    try:
        return datetime.strptime(texto.strip(), padrao).replace(tzinfo=FUSO)
    except ValueError:
        return None


def normalizar_id(texto):
    """Troca acentos, espaços e símbolos por hífen, para o id servir de nome de arquivo."""
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^A-Za-z0-9_]+", "-", sem_acento).strip("-")


def valido_ate(linha):
    """Fim do prazo de aposta, nunca depois do fim do dia do sorteio."""
    prazo = ler_data(linha["prazo_aposta"], "%d/%m/%Y %H:%M")
    dia = ler_data(linha["data_sorteio"], "%d/%m/%Y")
    fim_do_dia = dia.replace(hour=23, minute=59, second=59) if dia else None
    if prazo and fim_do_dia:
        return min(prazo, fim_do_dia)
    return prazo or fim_do_dia


def baixar(caminho):
    """Baixa um arquivo do site publicado. Devolve None se ainda não existe (404)."""
    url = f"{URL_PAGES}/{caminho}?_={int(time.time())}"
    try:
        with urllib.request.urlopen(url, timeout=30) as resposta:
            return resposta.read()
    except urllib.error.HTTPError as erro:
        if erro.code == 404:
            return None
        raise


def escrever_saida(nome, valor):
    arquivo = os.getenv("GITHUB_OUTPUT")
    linha = f"{nome}={valor}"
    if arquivo:
        with open(arquivo, "a", encoding="utf-8") as f:
            f.write(linha + "\n")
    print(linha)


def construir():
    aba = abrir_aba()
    _, linhas = ler_linhas(aba)
    agora = datetime.now(FUSO)

    bruto = baixar("manifest.json")
    no_ar = {a["id"]: a for a in json.loads(bruto)["audios"]} if bruto else {}
    ao_vivo = {id_: a["sha"] for id_, a in no_ar.items()} if bruto else None

    if SITE.exists():
        shutil.rmtree(SITE)
    (SITE / "audios").mkdir(parents=True)

    entradas, publicar, arquivar, vistos, problemas = [], [], [], set(), []

    def falhar(mensagem):
        problemas.append(mensagem)
        print(f"::warning::{mensagem}")

    for numero, linha in linhas:
        if linha["status"] not in ("Aprovado", "Publicado"):
            continue
        id_planilha = linha["id"].strip()
        id_ = normalizar_id(id_planilha)
        texto = linha["texto_final"].strip()
        if not ID_VALIDO.match(id_):
            falhar(f"Linha {numero}: o id '{id_planilha}' está vazio ou não pode ser usado. Use letras, números e hífen.")
            continue
        if id_ in vistos:
            falhar(f"Linha {numero}: o id '{id_planilha}' está repetido em outra linha. Use um id diferente para cada anúncio.")
            continue
        if not texto:
            falhar(f"Linha {numero} ({id_planilha}): o texto_final está vazio.")
            continue
        vistos.add(id_)
        limite = valido_ate(linha)
        if limite is None:
            falhar(f"Linha {numero} ({id_planilha}): sem data_sorteio nem prazo_aposta válidos (use o formato dd/mm/aaaa).")
            continue
        if agora > limite:
            arquivar.append(id_planilha)
            continue

        try:
            voz = normalizar_voz(ler_voz(linha))
        except ValueError as erro:
            falhar(f"Linha {numero} ({id_planilha}): {erro}.")
            continue

        sha = hash_audio(texto, voz)
        sha_texto = hash_texto(texto)
        aprovado_no_ar = True
        destino = SITE / "audios" / f"{id_}.mp3"
        mp3 = baixar(f"audios/{id_}.mp3") if ao_vivo and ao_vivo.get(id_) == sha else None
        if mp3:
            destino.write_bytes(mp3)
        else:
            try:
                sintetizar(texto, destino, voz)
            except Exception as erro:
                falhar(f"Linha {numero} ({id_planilha}): não foi possível gerar o áudio: {erro}")
                # Se o texto é o mesmo que já está no ar, mantém o áudio anterior até a próxima tentativa.
                # Manifestos antigos não têm sha_texto; neles o próprio sha é o hash do texto.
                anterior = no_ar.get(id_)
                if not anterior or anterior.get("sha_texto", anterior["sha"]) != sha_texto:
                    continue
                mp3 = baixar(f"audios/{id_}.mp3")
                if not mp3:
                    continue
                destino.write_bytes(mp3)
                sha = anterior["sha"]
                aprovado_no_ar = False
        entradas.append({
            "id": id_, "arquivo": f"audios/{id_}.mp3", "sha": sha, "sha_texto": sha_texto,
            "valido_ate": limite.isoformat(),
        })
        if linha["status"] == "Aprovado" and aprovado_no_ar:
            publicar.append({"id": id_planilha, "sha": sha})

    entradas.sort(key=lambda e: e["id"])
    manifesto = {"atualizado_em": agora.isoformat(timespec="seconds"), "audios": entradas}
    (SITE / "manifest.json").write_text(json.dumps(manifesto, ensure_ascii=False, indent=2), encoding="utf-8")
    (SITE / "index.html").write_text(PAGINA_INICIAL, encoding="utf-8")

    ESTADO.parent.mkdir(parents=True, exist_ok=True)
    ESTADO.write_text(
        json.dumps({"publicar": publicar, "arquivar": arquivar, "falhas": problemas}, ensure_ascii=False),
        encoding="utf-8",
    )

    novo = {e["id"]: e["sha"] for e in entradas}
    print(f"Áudios no ar: {len(entradas)} | a marcar como Publicado: {len(publicar)} | vencidos: {len(arquivar)} | falhas: {len(problemas)}")
    escrever_saida("mudou", "true" if ao_vivo is None or novo != ao_vivo else "false")
    escrever_saida("falhas", len(problemas))


def _sha_da_linha(linha):
    try:
        return hash_audio(linha["texto_final"], normalizar_voz(ler_voz(linha)))
    except ValueError:
        return None


def marcar():
    estado = json.loads(ESTADO.read_text(encoding="utf-8"))
    aba = abrir_aba()
    cabecalho, linhas = ler_linhas(aba)
    por_id = {l["id"].strip(): (n, l) for n, l in linhas}

    for item in estado["publicar"]:
        achado = por_id.get(item["id"])
        if achado and achado[1]["status"] == "Aprovado" and _sha_da_linha(achado[1]) == item["sha"]:
            atualizar_linha(aba, cabecalho, achado[0], {"status": "Publicado"})
            print(f"{item['id']}: Publicado")

    for id_ in estado["arquivar"]:
        achado = por_id.get(id_)
        if achado and achado[1]["status"] in ("Aprovado", "Publicado"):
            atualizar_linha(aba, cabecalho, achado[0], {"status": "Arquivado"})
            print(f"{id_}: Arquivado (venceu)")

    for mensagem in estado.get("falhas", []):
        print(f"::error::{mensagem}")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("acao", choices=["construir", "marcar"])
    args = ap.parse_args()
    {"construir": construir, "marcar": marcar}[args.acao]()


if __name__ == "__main__":
    main()
