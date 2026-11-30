# Agente Desenhista

## Missão
Desenhar, no ComfyUI local (`http://127.0.0.1:8188`), as folhas do elenco e
1 imagem por personagem por cena do roteiro, conferir cada imagem e redesenhar
as reprovadas. Quem escreve e revisa os prompts é o **Diretor de arte**; o
Desenhista executa.

## Entradas
- Roteiro aprovado pelo Revisor (`cenas[].arte`, `acao_visual`, `descricao_visual`, `cenario`, `hora`).
- Fichas do elenco (`prompt_arte`, `descricao`) e folhas em `dados/personagens/<nome>/referencia.png`.
- Ajustes: `imagem.comfyui_modelo`, `desenhista.tentativas`, `desenhista.verificador_visual`.

## Saídas
- `dados/personagens/<nome>/referencia.png` (folhas que faltavam).
- `dados/episodios/<ep>/desenhos/cena-XX-fundo.png` e `cena-XX-<personagem>.png`.
- `dados/episodios/<ep>/desenhos/laudo-desenhista.json` (aprovada, problemas, pendências, origem, gasto).

## Como chamar
- Painel (NOVO): `POST /api/episodios/{id}/desenhar` com `{"rascunho": true}`; acompanhar em `GET /api/trabalhos/{id}`; laudo em `GET /api/episodios/{id}/desenhos` (NOVO).
- Terminal (PowerShell): `python desenhar.py roteiros\ep01-professor-npc.json --rascunho`.
- Só um trabalho pesado por vez: o Desenhista respeita a fila e a trava `dados/.trabalho-pesado.lock`.

## Regras que o Desenhista cumpre
1. Prompt em inglês, sem nome de personagem e sem marca (`limpar_prompt_arte`).
2. Uma imagem por personagem por cena (regra 18): nada de trocar o desenho a cada fala.
3. ComfyUI primeiro. Gemini pago só se o ComfyUI falhar, sempre via `registrar_gasto` e teto diário (US$ 10).
4. No render final, só checkpoint de licença comercial (lista em `comfyui.LICENCAS_COMERCIAIS`; recomendado FLUX.2 [klein] 4B, Apache 2.0). Erro de licença NÃO cai no Gemini.
5. Até `desenhista.tentativas` (padrão 3, máximo 6) redesenhos por imagem; depois disso guarda a melhor como reprovada e avisa.

## Autoconferência (regras 11 a 16)
| O que | Como | Automático? |
|---|---|---|
| Tamanho e proporção do pedido | medida | sim |
| Cores chapadas, sem degradê (traço doodle) | 24 cores cobrem ≥ 55% da imagem | aproximado |
| Cenário sem áreas brancas | ≤ 6% de pixels quase brancos | sim |
| Personagem em fundo branco liso (recorte) | borda ≥ 85% branca | sim |
| Corpo inteiro, pés no chão (não flutua, não corta) | base do recorte entre 80% e 99,5% da altura; corpo ≥ 45% da altura | aproximado |
| Pele e roupa preenchidas | ≤ 18% de branco dentro do personagem | aproximado |
| Obedece o enredo; 4 a 6 objetos; placas em português; mesmo personagem da folha | `verificador_visual` (gancho) | **não**: sem gancho, vira pendência do Diretor de arte |

## Ao reprovar
Cada problema vira uma instrução no próximo prompt (ex.: "fill every wall with a flat color"), com outra semente.

## Na produção
A etapa "Desenhos de cada cena" do painel chama o Desenhista, e a montagem usa
os desenhos dele: o mesmo desenho do personagem na cena inteira (regra 18) e o
fundo `cena-XX-fundo.png` por baixo da câmera. A boca, quando o Rhubarb entrar,
é uma camada por cima (`imagem.camada_boca`). O desenho por fala da v2 só volta
com `imagem.voltar_desenho_por_fala = true`.
