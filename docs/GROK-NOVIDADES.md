# Novidades para o Grok

O que mudou no estúdio para o agente, do mais novo para o mais antigo. Toda melhoria que
afeta o Grok (rotas, comandos, regras de uso ou o prompt) entra aqui e aparece no painel
em Sistema › Integração e no Manual (/grok).

## 2026-12-02 · Elenco de apoio e figurantes
- O personagem tem `categoria` (`fixo`, `coadjuvante`, `apoio`, `figurante`) e `lugar`
  (banco 11). O Seu Tião é coadjuvante da escola.
- O roteiro cria quem o lugar pede em `novos_personagens` com `categoria` e `lugar`: até 2 que
  falam e até 2 figurantes (sem voz) por episódio.
- Cada cena pode ter `figurantes`: `grupo` (bonecos ao fundo, 1 a 4), `multidao` (camada de gente,
  `densidade` pouca|cheia) ou `criado` (o figurante da história, pelo `nome`), com `acao`
  parados|fila|passando|plateia|conversando. No close não aparecem.
- Roteiro novo da IA: o Léo fala sempre e no máximo 4 falam no Short (6 no longo), fora o Narrador.
  Ao revisar um roteiro, cobre isso e sugira figurantes quando o lugar estiver vazio demais.

## 2026-12-02 · Sem rascunho: toda produção sai em 1080p
- `POST /api/agente/episodios/{id}/produzir`: o campo `rascunho` é ignorado; sai sempre em 1080p com qualidade final.
- Aprovar roteiro e desenhos ficou opcional antes de produzir (não dá mais 409 CHECKPOINT_PENDENTE). Prévia e publicação continuam só do Julio.
- A licença comercial (regra 19) é conferida em toda produção.

## 2026-12-02 · Docker do PC com controle no painel (liga só o que precisa)
- `GET /api/agente/pc/demanda` agora traz `servicos` (comfyui, ouvido, voz, motor25d), `desligar_agora`, `ocioso_min` e `modo`. O porteiro liga só esses serviços.
- Ajustes › Docker do PC (só o Julio): Automático, Ligado por 1 h ou Desligado; minutos parado antes de desligar; se o Ateliê pode ligar o PC (padrão: não).
- Com o Docker desligado em Ajustes, produção e desenho esperam na fila: avise o Julio em vez de insistir.

## 2026-12-02 · Sala de roteiristas (ideias engraçadas votadas pelas IAs)
- `POST /api/agente/sala` `{pilar, quantas}`: abre a sala (Gemini, DeepSeek e Claude fazem brainstorm e votam nas ideias umas das outras). Roda em segundo plano.
- `GET /api/agente/sala`: a última rodada, ranqueada: título, premissa, gancho, virada, final, elenco, nota e títulos alternativos.
- No painel, a ideia escolhida vira episódio com o briefing guardado: o roteiro é escrito a partir do gancho, da virada e do final.

## 2026-12-02 · Voz principal: Chatterbox, com a entonação dada pelo roteiro
- Cada fala do roteiro aceita `intensidade` (1 contido .. 5 explosão), `ritmo` (lento|normal|rapido) e `enfase` (uma palavra da própria fala). Sem eles, a intensidade vem da emoção.
- A voz sai no Chatterbox (MIT) na placa do PC; sem o PC, o episódio inteiro sai no Edge (aviso no trabalho). Fala que embola é refeita com menos exagero (conferência de fala).
- A mesa das IAs pode ajustar `intensidade` e `ritmo` na rodada de direção.

## 2026-12-02 · Ateliê do elenco (melhora os personagens com o estúdio ocioso)
- `GET /api/agente/atelie`: o que falta em cada personagem (bocas, ângulos, bocas de lado, ações), a fila e as propostas esperando o Julio.
- `POST /api/agente/atelie/pedidos` `{personagem, tipo: angulo|boca|sequencia|refazer, alvo, nota}`: pede uma melhoria (sobe para a frente da fila). Ex.: `{"personagem":"Tucano","tipo":"refazer","alvo":"angulo-perfil","nota":"tom de pele igual ao da arte de frente"}`.
- Aprovar/descartar propostas é só do Julio (403 `ATELIE_SO_JULIO`).
- Kit de ângulos agora tem bocas de lado (`angulo-perfil-C/D`, `angulo-tres-quartos-C/D`): no 2,5D o personagem continua falando quando a câmera gira.

## 2026-12-01 · Estilo do vídeo: 2D clássico ou 2,5D (câmera 3D)
- O 2,5D também faz o vídeo longo 16:9 do YouTube (com `longo: true`); o enquadramento se adapta ao formato.
- Vozes: o automático usa só as vozes brasileiras (Antonio e Francisca), com tons diferentes por personagem; as multilíngues escorregavam para o espanhol e ficaram só como escolha manual. Voz de idoso não desce mais que -30 Hz.
- `POST /api/agente/episodios` aceita `"estilo": "2d" | "2-5d"` (padrão `2d`); a resposta traz o `estilo`.
- `POST /api/agente/episodios/{id}/produzir` aceita `"estilo"` (sem ele, usa o do episódio). Funciona no Short e no longo.
- O roteiro, as aprovações e a mesa das IAs são os mesmos nos dois estilos. No 2,5D, as etapas do trabalho são: … vozes, som, **Câmera 3D**, **Render 2,5D (PC)**, capas, agendamento.
- O render 2,5D precisa do PC ligado (o porteiro liga o motor sozinho). PC desligado: o trabalho espera na fila.

## 2026-12-01 · Motor 2,5D (câmera 3D) no PC
- Novo serviço `motor25d` no Docker do PC (porta 8191): recebe um pacote (roteiro cronometrado, artes do elenco, cenário, áudio) e devolve o MP4 no estilo câmera 3D. Formato em `motor25d/README.md`.
- O porteiro do PC agora liga e desliga também o motor, e não desliga no meio de um render.
- Ainda não aparece nos episódios: a opção "Estilo do vídeo: 2,5D" chega no próximo passo.

## 2026-12-01 · Mesa das 3 IAs (roteiro e direção, ao vivo)
- O roteiro passa por uma mesa: quem escreve (Ajustes › Roteiro) e as outras IAs com chave (Gemini, DeepSeek, Claude). Cada revisor lê o que os outros disseram.
- Se a IA escolhida cai, outra escreve no lugar. Quem cai sai da mesa (`fora_da_mesa`) e as outras seguem.
- Depois do roteiro, a mesa discute a **direção** (câmera, desenho, emoção, ação e efeito de cada fala). Quem escreveu decide. O texto aprovado nunca muda; sugestões de texto ficam em `sugestoes_texto` para o Julio.
- `GET /api/episodios/{id}/mesa` (painel) devolve a conversa, gravada a cada fala (`ao_vivo`). Desligar a rodada de direção: Ajustes › Roteiro `mesa_direcao: false`.

## 2026-12-01 · Porteiro do Docker do PC e banner de etapas
- `GET /api/agente/pc/demanda`: `precisa` (há desenho ou produção na fila/rodando, ou pedido avulso nos últimos 10 min), `motivos`, `rodando`, `na_fila`, `pc_online`. Quem lê é o porteiro do PC, que liga e desliga o ComfyUI e o ouvido.
- Com o PC desligando o Docker sozinho, o primeiro desenho de uma produção pode levar 1 a 2 min a mais para começar. Não é erro.
- Painel: banner fixo com etapa anterior, atual e próxima, que minimiza.

## 2026-12-01 · Revisor reserva: Gemini grátis e DeepSeek
- O revisor do roteiro agora é uma lista tentada em ordem: Gemini (chave `gemini_gratis` primeiro, depois a dos desenhos), DeepSeek e Claude, sem repetir quem escreveu.
- `deepseek` também pode ser o roteirista (Ajustes › Roteiro).
- No debate, `revisor` traz quem revisou de verdade, e `revisores_falharam` lista quem não respondeu.
- `_segredos` em Ajustes passa a incluir `gemini_gratis` e `deepseek` (só diz se existe; nunca o valor).

## 2026-12-01 · Refazer roteiro e nota das IAs na lista
- `POST /api/episodios/{id}/roteiro` (painel) aceita `{"pedido": "..."}`; sem pedido, usa o motivo da reprovação do roteiro.
- `GET /api/agente/episodios` traz `nota_ia` (nota final Gemini x Claude) e `alteracao_ia` (% das falas que a reescrita mudou).
- O debate (`debate_roteiro`) tem `alteracao_pct` e `reescrita_usada`.

## 2026-12-01 · Duas IAs discutem o roteiro
- Quando a IA escreve um roteiro, a OUTRA IA revisa (Gemini escreve -> Claude revisa, ou o contrário):
  nota de 0 a 10 em gancho, sátira, ritmo, final e personagens, e até 3 dicas. Nota abaixo de 7: uma reescrita.
- A conversa vem em `GET /api/agente/episodios/{id}` no campo `debate_roteiro` (mensagens, nota_final, decisao).
- Use as notas e as dicas para propor melhorias; aprovar o roteiro continua sendo pelo checkpoint de sempre.

## 2026-12-01 · Endereço na internet
- `https://estudio.roterizacao.cloud/grok`: o manual, aberto pela internet.
- `/api/agente/...` no mesmo endereço: para ler, acrescente `?chave=<chave de leitura>`; para agir,
  mande o cabeçalho `X-Estudio-Token`. A chave na URL não vale para ações (403).
- O resto do endereço é o painel do Julio, com o login dele: não é para você.
- O Julio pode gerar um token ou uma chave de leitura novos (Integração › Acesso do Grok). A antiga para na hora;
  se der 401 de repente, peça a credencial nova ao Julio.

## 2026-12-01 · O estúdio mudou para o servidor
- O painel oficial agora roda no servidor .24, 24 h: `http://100.80.78.66:8810` (rede do Tailscale). O painel
  do PC foi desligado.
- O `estudio.ps1` já aponta para lá (`$env:ESTUDIO_URL`) e usa o token de `%LOCALAPPDATA%\e-se-fosse\token-agente.txt`.
  Chamando a API direto, mande `X-Estudio-Token`: no servidor, todo `/api` pede token.
- Desenho e vídeo esperam o PC da noite: o ComfyUI do PC é usado pela rede. Trabalho "na fila" com o PC
  desligado é normal.

## 2026-12-01 · Estúdio 24 h e acesso pela internet (em preparação)
- O estúdio vai rodar 24 h num servidor. Desenho e vídeo esperam o PC da noite ligar (ComfyUI).
  O estado aparece em `/api/integracao` (`pc_noturno`): trabalho de desenho ou vídeo "na fila" à noite é normal.
- Haverá um endereço público só para você, que abre apenas `/grok` e `/api/agente/*`. Para ler (GET), dá para
  mandar `?chave=<chave de leitura>` na URL. Para agir (POST/PUT/PATCH), só com o cabeçalho `X-Estudio-Token`.
  A chave na URL nunca vale para ações.

## 2026-12-01 · Um link só e conferência de versão
- O manual `/grok` traz as instruções completas no topo. Basta este link.
- `GET /grok/versao` devolve a versão do manual. No começo de cada sessão e uma vez por dia,
  confira; se mudou, releia `/grok` (ou `/grok.md`, em texto).

## 2026-12-01 · Atividade do Grok e identificação
- Toda chamada à API do agente fica registrada e aparece no painel em Integração › Atividade do Grok.
- Identifique-se com `X-Estudio-Agente: grok` e diga o que está fazendo com `X-Estudio-Tarefa`.
  No `estudio.ps1`, use `$env:ESTUDIO_AGENTE` e `$env:ESTUDIO_TAREFA`.
- O prompt oficial fica em Integração (botão Copiar) e no Manual, em "Prompt do Grok".

## 2026-12-01 · CLI de gerentes e trava de 1080p
- Comandos novos no `estudio.ps1`: `manual`, `analises`, `conferencia <id>`, `gerentes [-Rodar]`,
  `papeis`, `contexto`, `relatorio <papel> -Arquivo`, `propor <papel> -Arquivo`, `validar <id>`,
  `moldes [-Quebrar]`, `pedidos [-Coletar]`, `tiktok` e `pilares`.
- Vídeo abaixo de 1080p (o rascunho em 720p) não vai para o YouTube nem para o TikTok
  (`VIDEO_ABAIXO_1080P`). O `laudo` explica o motivo.

## 2026-12-01 · Moldes dos virais e validação de pilar
- `GET/POST /api/agente/radar/moldes`: a estrutura do roteiro dos outliers do radar. Use o molde,
  nunca o conteúdo.
- `POST /api/agente/consultoria/validar/{id}`: nota de um pilar novo no YouTube. Validar não aprova.
- Proposta `novo_pilar` leva `pilar.termos`.

## 2026-11-30 · Manual do Grok e menu Integração
- Manual completo num link só: `/grok`. O OpenAPI do agente está em `/api/agente/openapi.json`.

## 2026-11-30 · Gerentes do estúdio
- O Grok pode assumir o Gerente de Qualidade ou o de Estúdio: `consultoria/papeis`, `contexto` e
  `relatorios`. Toda proposta nasce pendente, e só o Julio aprova.
