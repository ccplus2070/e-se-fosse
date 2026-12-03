# Zerar e refazer os roteiros (e a mesa com o Grok)

## Por quê
O "E se o recreio durasse o dia todo?" (ep. 15) saiu fraco porque nasceu do botão **usar** em
*Roteiros prontos*, que copia um roteiro antigo feito à mão (`roteiros/ep03-recreio-infinito.json`). O
"Refazer" rodou o roteirista novo, mas a reescrita pôs 6 personagens falando, foi recusada e a ideia foi
descartada: nada foi salvo e o roteiro antigo continuou na tela, sem aviso. O Gemini estava sem crédito e
o Grok não entrou na mesa (limite de 2 revisores, Grok por último).

Nenhum episódio foi publicado. O Julio quer zerar os roteiros e refazer todos com o modelo atual.

## Abordagens
- **A (escolhida):** manter os episódios (os temas) e reescrever o roteiro de cada um do zero; desenhos,
  vozes e vídeos antigos saem junto (não batem com o roteiro novo). Temas repetidos viram um só.
- B: apagar tudo e começar com temas novos. Perde os temas já escolhidos.

## O que muda
1. **Zerar e refazer** (`POST /api/episodios/zerar-roteiros`, botão em Episódios com confirmação):
   - só episódios **não publicados** (sem `youtube_id` e sem `saida/publicado-*.json`);
   - backup antes de tudo em `dados/.lixeira-zerar-<data>/`: as linhas do banco (episódio, roteiro,
     direção, checkpoints) em JSON e as pastas do episódio movidas para lá;
   - apaga roteiro revisado, direção e checkpoints; zera `episodio.roteiro`; volta o passo para o início;
   - tema repetido (mesmo tema normalizado): fica o de menor id, os outros vão para o backup e saem do banco;
   - reescreve **um episódio por vez** em segundo plano (mesma tarefa `roteiro-<id>` do botão Refazer, então
     a gaveta do episódio mostra ao vivo); falha num episódio não para os outros;
   - **sem produção automática** durante o lote (só roteiro);
   - o painel mostra o andamento (feitos, falhas, atual) e permite parar.
2. **Roteiros prontos aposentados:** os arquivos de `roteiros/` vão para `roteiros/antigos/` (git mv). A
   aba lista só a raiz (fica vazia) e explica que os modelos antigos foram aposentados.
3. **Reescrita corrige em vez de desistir:** quando a reescrita da mesa quebra uma regra (gente demais
   falando, Léo sem fala, etc.), o autor recebe os erros e corrige uma vez antes de desistir.
4. **Aviso no episódio:** se a última tentativa de roteiro falhou ou foi descartada, a gaveta mostra
   "a última tentativa não foi salva; este ainda é o roteiro anterior" com o motivo. Roteiro sem autor da
   IA vindo de `roteiros/` aparece como "modelo antigo".
5. **Mesa com o Grok:** até 3 revisores, ordem Grok, DeepSeek, Gemini, Claude (sem quem escreveu); quem
   cai (crédito, erro) é substituído pelo próximo da lista.

## Fora do escopo
- Opção 3 (vídeo de referência): fica para depois.
- Recarregar o Gemini (é do Julio, em ai.studio).

## Calls do construtor
- Passo inicial do episódio = o mesmo que um episódio novo recebe ao ser criado.
- O andamento do lote fica em memória (some se o container reiniciar; os roteiros já feitos ficam).
