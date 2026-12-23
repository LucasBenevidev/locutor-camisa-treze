# Locutor Camisa Treze

Locução automática para a Loteria Camisa Treze (Brasília): texto de propaganda escrito por IA, revisado por humano, narrado pelo Gemini 3.8 Flash TTS (voz masculina Puck ou feminina Laomedeia) e tocado na loja por um amplificador ligado ao computador por cabo.

Plano completo e arquitetura: [docs/plano.html](docs/plano.html).

## Teste rápido (Fase 1)

Requer Python 3 e a variável `GEMINI_API_KEY`.

```powershell
py -m pip install -r requirements.txt
py src/gerar_audio.py "Atenção! A Mega-Sena da Virada está acumulada." --voz Feminina -o saida/teste.mp3
```

Os áudios gerados localmente ficam em `saida/` (ignorada pelo git).

## Voz

A coluna `Voz` da planilha aceita `Masculina` (Puck) ou `Feminina` (Laomedeia); em branco, vale a masculina. Mudar a voz de um anúncio já publicado refaz o áudio no próximo clique no menu Locutor. O estilo da locução fica em `ESTILO`, em `src/gerar_audio.py`; alterá-lo refaz todos os áudios.

As pausas `<break time="700ms"/>` do texto_final viram pausa curta ou, a partir de 1 segundo, longa. O Gemini não controla a duração exata. Outras tags são ignoradas.

Escreva os preços por extenso, como se fala ("treze e cinquenta"), e ouça o áudio. Nos testes, "13 e cinquenta" foi ouvido como "três e cinquenta" em um dos áudios.

Se o Gemini falhar, o anúncio cujo texto não mudou continua no ar com o áudio anterior, e o aviso segue por e-mail.

## Player da loja (notebook Windows)

A pasta [player/](player/) tem o que roda no notebook da lotérica, sem precisar de Python: `Iniciar-Locucao.ps1` baixa os áudios do GitHub Pages, remove os vencidos, monta uma playlist com uma vinheta instrumental (`vinheta.mp3`, composição própria) entre os anúncios e abre o VLC em loop. `Instalar.bat` copia tudo para `C:\Locutor`, cria o atalho "Iniciar locução" e agenda o fechamento do VLC todo dia às 20h. Instruções para o gerente em [player/LEIA-ME.txt](player/LEIA-ME.txt).

## Áudio principal

A linha de id `principal` da planilha é o anúncio institucional da loja, que toca todos os dias junto com os demais. O `prazo_aposta` fica bem à frente para ele não sair do ar sozinho. Para trocá-lo, edite o `texto_final`, mude o status para Aprovado e use o menu Locutor.

## Rascunhos com IA (Fase 2)

Lê as linhas com status Pendente da planilha, pede o texto ao Gemini e grava em `texto_ia` e `texto_final`, mudando o status para "Em revisão". Use `--dry-run` para ver sem gravar.

Requer a variável `GEMINI_API_KEY` e a chave da conta de serviço do Google em `~/.config/locutor/service-account.json` (no GitHub Actions, os secrets `GEMINI_API_KEY` e `GOOGLE_SERVICE_ACCOUNT_JSON`). O modelo pode ser trocado com `GEMINI_MODEL`.

```powershell
py src/gerar_rascunhos.py --dry-run
```
