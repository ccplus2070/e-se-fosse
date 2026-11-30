# Estúdio "E Se Fosse?" — contexto para agentes

Cole este documento no agente antes de pedir qualquer coisa. Ele descreve o que
o projeto é, o que já funciona, as regras que não podem ser quebradas e a API
pela qual o agente conversa com o painel.

---

## 1. O que é

Um estúdio local que produz, sozinho, um canal de desenho animado de humor para
o YouTube. Um comando leva do tema ao vídeo pronto e agendado.

- **Canal:** "E Se Fosse?" — histórias "E se…?" em desenho animado
- **Público:** 10 a 16 anos. **Nunca** marcar os vídeos como "feito para crianças"
- **Idioma:** sempre português do Brasil
- **Formatos:** Short 9:16 (35 a 60 s) e vídeo longo 16:9 (5 a 6 min)
- **Onde roda:** Windows (`D:\Youtube\e-se-fosse`, `rodar-local.ps1`) ou Docker no notebook
  Linux (`implantar.ps1`); painel em `http://127.0.0.1:8810`

O fluxo tem 10 etapas, nesta ordem:

```
Tema → Roteiro → Personagens novos → Desenhos do elenco →
Desenhos de cada cena → Vozes → Som e trilha → Cenas →
Montagem → Capas → Agendamento
```

---

## 2. Regras que não podem ser quebradas

Estas regras vieram de pesquisa e de erros já cometidos. Quebrar qualquer uma
delas custa dinheiro, retenção ou o canal inteiro.

### Conteúdo

1. **Nunca marcar "feito para crianças".** Isso desliga comentários, tela final,
   notificações e anúncio personalizado. O público é 10–16, não criança pequena.
2. **Sem marca registrada no tema**, salvo se o ajuste `permitir_marcas` estiver
   ligado. O padrão troca "Harry Potter" por "uma escola de magia". Sátira é
   legítima, mas o YouTube bloqueia por robô antes de julgar.
3. **Nunca incentivar compra** nem pedir dinheiro: regra de qualidade do YouTube
   para conteúdo jovem.
4. **Mostrar, não narrar:** pelo menos 60% das falas são de personagens.
5. **Sem vinheta no início.** A história começa no segundo zero.
6. **Sem "inscreva-se" no meio.** Derruba a curva de retenção.
7. **Fim pede comentário de uma palavra** e traz o gancho do próximo episódio.
8. **Bolinha, a mascote, aparece em todo episódio.**
9. **Callback:** todo roteiro cita algo de um episódio anterior.
10. **Fila mínima de 7 dias** de episódios prontos antes de publicar.

### Imagem

11. **O desenho obedece o enredo.** Se a história dá três braços ao personagem,
    o desenho tem três braços. O roteiro carrega um campo `arte` com a instrução
    **em inglês**, por personagem.
12. **Nunca escrever o nome de um personagem nosso dentro da instrução de
    desenho.** "Tucano" vira um tucano de verdade na imagem. O painel troca por
    "the other kid" automaticamente.
13. **Pés no chão.** Personagem no ar dentro da sala parecia estar voando.
14. **Cenário sem área branca, mas simples:** esboço com 4 a 6 objetos grandes,
    não ilustração densa.
15. **Letreiro em português:** PADARIA, SORVETE, ESCOLA. Nunca em inglês.
16. **Traço do canal:** doodle simples, contorno preto grosso e limpo **sem
    tremido**, cores chapadas, olhos grandes, sem sombra nem degradê.

### Técnica

17. **Legenda nunca cobre rosto nem ação**, e fica fora das zonas que a interface
    do Shorts cobre (direita e base).
18. **Uma imagem por personagem em cada cena.** Trocar o desenho para mexer a
    boca fazia o personagem piscar.
19. **Licença comercial obrigatória** em todo modelo de voz, imagem e som. O
    painel bloqueia motores não comerciais no render final.

---

## 3. O que já funciona

| Parte | Como está |
|---|---|
| **Roteiro** | Gemini ou Claude Code escrevem e o painel confere contra as regras |
| **Desenho** | FLUX.2 klein local (grátis, ~55 s/imagem), Gemini como reserva |
| **Voz** | Edge TTS; o app escolhe tom, velocidade e espécie por personagem |
| **Som** | 31 efeitos, ambientes e trilhas sintetizados pelo próprio estúdio |
| **Câmera** | Pan, zoom, corte para quem fala, personagens atravessando o quadro |
| **Montagem** | ffmpeg; exporta Short 9:16 e longo 16:9 |
| **Capas** | 3 por episódio, para o teste A/B do YouTube |
| **Galeria** | Ver, arquivar e apagar episódios |
| **Linha do tempo** | Acompanha cada etapa da produção ao vivo |

### O que falta

- **Upload para o YouTube** (precisa de projeto no Google Cloud e auditoria da API)
- **Vídeo longo de verdade** (hoje é o mesmo conteúdo em 16:9; falta o modelo
  "Chamados", com história guarda-chuva e capítulos)
- **Radar de virais** está escrito mas não ligado na rotina
- **Boca sincronizada** com a fala (Rhubarb)

---

## 4. Como o agente conversa com o painel

Base: `http://127.0.0.1:8810` (no modo notebook, pelo túnel ssh: `http://127.0.0.1:18810`
para o agente). Tudo é JSON. **Quando `ESTUDIO_TOKEN` está definido, há token**:
header `X-Estudio-Token` em `/api/agente/*` e em toda escrita (com `ESTUDIO_LAN=1`, em
tudo). O agente nunca apaga, nunca vê chave e não aprova prévia nem publicação.

> **Grok Bot:** use a API do agente (`/api/agente/*`) pelo `estudio.ps1`, descrita em
> `docs/GROKBOT.md` e no `docs/openapi-agente.json`. As rotas abaixo são as da tela.

### Produzir um episódio do zero

```http
POST /api/episodios
{"tema": "E se o professor fosse um NPC?", "pilar": "Escola"}
→ {"id": 7, ...}

POST /api/episodios/7/produzir
{"rascunho": true}
→ {"id": 3, "etapas": [...], "estado": "na_fila"}

GET /api/trabalhos/3          # repetir a cada 2 s
→ {"estado": "rodando", "progresso": 0.46, "etapa_atual": "Vozes",
   "etapas": [{"chave":"roteiro","estado":"pronto","detalhe":"…"}]}
```

`estado` termina em `pronto`, `falhou` ou `cancelado`.
`pilar` aceita Escola, Família, Jogo, Brasil, Sátira e os tipos `Sátira > Filmes`,
`Sátira > Escola`, `Sátira > Jogos` e `Sátira > Contos e lendas`.

### Ler e mexer no resto

| Para | Chamada |
|---|---|
| Situação geral | `GET /api/estado` |
| O que funciona agora | `GET /api/diagnostico` |
| Lista de episódios | `GET /api/episodios` |
| Vídeos e capas prontos | `GET /api/galeria` |
| Arquivar episódio | `POST /api/galeria/{pasta}/arquivar` |
| Apagar de vez (só o Julio) | `DELETE /api/galeria/{pasta}?confirmar=sim` |
| Elenco com voz e desenhos | `GET /api/personagens` |
| Cadastrar personagem | `POST /api/personagens` |
| Desenhar personagem | `POST /api/personagens/{id}/arte` |
| Criar a voz dele | `POST /api/personagens/{id}/voz` |
| Ouvir uma fala | `POST /api/personagens/{id}/ouvir` |
| Direção de áudio da cena | `GET /api/episodios/{id}/audio` |
| Biblioteca de som | `GET /api/som/situacao` |
| Ler/gravar ajustes (gravar: só o Julio) | `GET` / `PUT /api/ajustes` |
| Guardar chave de API (só o Julio) | `PUT /api/ajustes/segredo` |
| Baixar vídeo ou capa | `GET /api/arquivo/{caminho}` |
| Banco de imagens (vetor e imagem) | `GET /api/banco-imagens?tipo=vetor` |
| Movimentos do esqueleto vetorial | `GET /api/vetor/movimentos` |

**Vetor ou imagem:** cada personagem é desenhado por IA (imagem) ou pelo esqueleto
vetorial animado (vetor), à escolha do Julio. As regras de imagem (11 a 16) valem
para os dois; no vetor, a 13 (pés no chão), a 16 (traço) e a 18 (uma imagem por
personagem por cena) são garantidas pelo código.

**Trabalho pesado é um por vez:** o painel tem fila. Não dispare várias produções
ao mesmo tempo esperando paralelismo.

---

## 5. Formato do roteiro

É o contrato entre quem escreve e quem produz. Um agente que gere roteiro
precisa devolver exatamente isto:

```json
{
  "titulo": "E se o professor fosse um NPC?",
  "pilar": "Escola",
  "mascote": "Bolinha",
  "hud_rotulo": "FALAS REPETIDAS",
  "quadro0": {"texto": "O PROFESSOR É UM NPC?!", "personagem": "Léo",
              "emocao": "panico", "duracao": 1.8},
  "cenas": [{
    "id": 1,
    "cenario": "sala-de-aula",
    "hora": "dia",
    "camera": "close|medio|aberto",
    "descricao_visual": "o que acontece, em português",
    "arte": [{"personagem": "Léo",
              "desenho": "IN ENGLISH: a frantic cartoon boy with THREE arms, holding a pencil in one hand…"}],
    "personagens": [{"nome": "Léo", "emocao": "panico"}],
    "falas": [{"personagem": "Léo", "texto": "até 14 palavras", "emocao": "panico"}],
    "resolvidos": 0,
    "palavra_chave": "ATÉ 3 PALAVRAS",
    "onomatopeia": "PUF!",
    "piada": false
  }],
  "pergunta": "pergunta de uma palavra",
  "comentario": "Comenta NPC",
  "gancho": "Próximo: e se…?",
  "capas": [{"texto": "ATÉ 4 PALAVRAS", "personagem": "Léo"}],
  "novos_personagens": []
}
```

Valores aceitos:
- `cenario`: sala-de-aula, corredor-escola, recreio, rua, casa, quarto, praca
- `hora`: dia, tarde, roxo, noite
- `emocao`: neutro, feliz, panico, surpresa, triste, bravo, empolgado
- Máximo 3 personagens e 3 falas por cena; a última cena tem `"piada": true`

### Elenco atual

| Nome | Papel | Voz |
|---|---|---|
| Léo | protagonista, ansioso e dramático | jovem, masculina, acelerada |
| Bolinha | mascote, vira-lata caótica | late, tom agudo |
| Dona Sônia | professora cansada e irônica | adulta, feminina, lenta |
| Mel | colega hiperativa | jovem, feminina, muito acelerada |
| Tucano | colega preguiçoso | jovem, masculina, arrastada |
| Seu Jorge | vizinho rabugento | idosa, masculina, grave |

Personagem novo: declare em `novos_personagens` (máximo 2 por episódio) com
`nome, papel, descricao, nunca_faz, bordoes, prompt_arte` (este último em inglês).
O painel cadastra, desenha e dá voz sozinho.

---

## 6. Onde está o quê

```
D:\Youtube\e-se-fosse\
  app\
    main.py              servidor e rotas
    config.py            ajustes; chaves no cofre do Windows
    banco.py             SQLite
    servicos\
      roteirista.py      a IA escreve e o painel confere
      producao.py        orquestra as 10 etapas
      produtor.py        monta as cenas quadro a quadro
      camera.py          pan, zoom, cortes, travessias
      montagem.py        compõe o quadro e chama o ffmpeg
      imagem_ia.py       desenho (FLUX.2 local ou Gemini)
      comfyui.py         fala com o ComfyUI
      elenco_audio.py    escolhe voz, ambiente, efeitos e trilha
      voz.py             Edge TTS, VoiceStudio, ElevenLabs
      som_sintetico.py   gera os 31 sons do estúdio
      galeria.py         listar, arquivar, apagar
      fila.py            fila com linha do tempo
      diagnostico.py     testa o que está funcionando
      radar.py           virais do YouTube (escrito, não ligado)
  dados\                 banco, episódios, personagens, cenários, som
  roteiros\              roteiros em JSON
  piloto.py              produção automática pela linha de comando
  produzir.py            produz os roteiros da pasta
  gerar_arte.py          folhas, kits e cenários
  gerar_movimento.py     sequências de andar, erguer o braço, levar susto
```

Para subir: `.\iniciar.ps1`. O ComfyUI precisa estar rodando em
`http://127.0.0.1:8188` para o desenho sair de graça; sem ele, o painel cai no
Gemini e avisa.

---

## 7. Como escrever código aqui

- **Português** em nomes, comentários e mensagens de erro.
- **Comentários explicam o porquê**, não o quê. Prefira explicar a decisão.
- **Nada de trabalho pesado no laço de eventos:** use `asyncio.to_thread`. Uma
  renderização síncrona já travou o painel inteiro.
- **Guarde o que se repete entre quadros.** Redimensionar o cenário a cada quadro
  deixava o render 20 vezes mais lento.
- **Erro tem que dizer o que fazer.** "NoneType object is not iterable" não ajuda
  ninguém; "sem cota: ative a cobrança no AI Studio" ajuda.
- **Toda imagem paga passa pelo contador** (`registrar_gasto`).

---

## 8. Armadilhas já encontradas

Não repita estas:

1. **VoiceStudio** exige aceitar a licença do modelo e reinicia em laço sem isso.
   O motor padrão dele é não comercial. Abandonado por ora.
2. **SDXL img2img não muda a pose.** Ou preserva a imagem, ou perde o personagem.
3. **Qwen-Image-Edit Q3_K_M** deforma o personagem e leva 5 minutos por imagem.
4. **Gemini inventa objetos** quando a instrução é vaga. Seja específico.
5. **O healthcheck do container do VoiceStudio** derruba o próprio container.
6. **O navegador guarda o JS antigo em cache.** O painel já manda versão na URL.
7. **O Bash do Claude Code não enxerga o drive F:.** Use PowerShell.
