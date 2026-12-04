# Motor 2,5D

Renderiza o estilo **"câmera 3D"** do canal: os personagens do elenco são recortes 2D (as mesmas artes de
`dados/personagens/<id>/<rosto>-<A|C|D>.png`) de pé dentro de cenários 3D com contorno de tinta, sombra,
profundidade de campo e uma câmera que voa, gira e dá chicotes. Roda no **Docker do PC** (Chromium sem
tela + three.js + ffmpeg); o estúdio do .24 manda o pacote pela Tailscale e recebe o MP4.

- Subir no PC: `docker compose --profile gpu up -d --build motor25d` (o porteiro liga e desliga depois).
- No .24: `ESTUDIO_MOTOR25D_URL=http://<IP Tailscale do PC>:8191` no `docker-compose.override.yml`.
- Cliente do estúdio: `app/servicos/motor25d.py` (`renderizar(pacote, arquivos, destino)`).
- Velocidade: ~0,7 s por quadro na CPU (Short de 40 s ≈ 15 min).

## Rotas

| Rota | O que faz |
|---|---|
| `GET /saude` | `{ok, fila, rodando}` (o porteiro lê para não desligar no meio de um render) |
| `POST /trabalhos` | corpo `{pacote, arquivos: {"nome.png": "<base64>"}}` → `202 {id}` |
| `GET /trabalhos/<id>` | `{estado: na_fila\|rodando\|montando\|pronto\|falhou, quadro, total, erro}` |
| `GET /trabalhos/<id>/video` | o MP4 |
| `DELETE /trabalhos/<id>` | apaga a pasta (o estúdio chama depois de baixar; sobra nada no PC) |

Nomes de arquivo só com `A-Z a-z 0-9 . _ -`. Pastas com mais de 24 h somem sozinhas.

## Pacote (`pacote.json`)

Tempos em segundos. Posições em metros, relativas ao centro do cenário (x para a direita, z para a câmera;
a parede do fundo fica em z ≈ -4,2).

```jsonc
{
  "versao": 1,
  "formato": {"largura": 1080, "altura": 1920, "fps": 30},
  "total": 38.4,
  "audio": "mix.wav",                                   // vozes + trilha + efeitos, já mixados
  "cenarios": {
    "sala": {"tipo": "sala-de-aula", "lousa": ["BOM DIA, TURMA!", "Página 10"]},   // 3D de verdade
    "corredor": {"tipo": "palco", "imagem": "fundo-corredor.png", "proporcao": 1.778,
                 "horizonte": 0.6, "chao": "#b98d63"}  // pintura da biblioteca como fundo dobrado
  },
  "atores": {
    "leo": {"nome": "Léo", "escala": 1.0, "pe_px": 49,
            "artes": {"neutro-A": "leo-neutro-A.png", "falando-C": "leo-falando-C.png"}}
  },
  "cenas":   [{"id": 1, "ini": 0, "fim": 6.2, "cenario": "sala", "posicoes": {"leo": [-0.2, 0.9]}}],
  "rostos":  {"leo": [{"ini": 1.9, "fim": 4.5, "rosto": "panico"}]},      // fora disso: neutro
  "boca":    {"leo": [0, 0, 0.4, 0.8]},                                    // 0..1 por quadro (volume da voz)
  "acoes":   [{"ator": "leo", "tipo": "pulo|susto|tremida", "ini": 8.1, "fim": 8.6}],
  "tomadas": [
    {"ini": 0, "fim": 1.8, "tipo": "voo", "ator": "sonia", "plano": "medio"},
    {"ini": 1.8, "fim": 2.1, "tipo": "chicote"},                           // emenda as vizinhas, com desfoque
    {"ini": 2.1, "fim": 4.6, "tipo": "orbita", "ator": "leo", "plano": "medio", "lado": 0.35, "giro": -0.9},
    {"ini": 4.6, "fim": 6.3, "tipo": "fala", "ator": "mel", "plano": "close"},
    {"ini": 6.3, "fim": 8.4, "tipo": "dois", "atores": ["leo", "mel"]},
    {"ini": 8.4, "fim": 10.9, "tipo": "impacto", "ator": "sonia"}         // zoom de impacto
  ],
  "legendas": [{"ini": 1.9, "fim": 2.3, "texto": "Gente…", "cor": "#ffd23f"}],
  "titulo":   {"linhas": ["E SE A PROFESSORA", "FOSSE UMA NPC?"], "ate": 1.9}
}
```

- **Rosto e boca:** o motor usa `<rosto>-<A|C|D>` conforme o volume da voz (A fechada, C meio, D aberta) e
  cai para `<rosto>-A` e depois `neutro-*` quando falta a arte.
- **Planos:** `close` (rosto e ombros), `medio` (cintura para cima), `aberto` (corpo inteiro).
- **Cortes:** `chicote` e `impacto` emendam com a tomada vizinha só no mesmo cenário; entre cenários é corte seco.
- **Palco:** a câmera gira no máximo ±0,55 rad, para não mostrar a borda da pintura.
- **Melhorias do motor (só com a chave `melhorias_motor` ligada; pacote sem estes campos = como antes):**
  - `"vida": "normal"`; nos cenários, `"noite": true` (estrelas) e `"fumaca": true` (cozinha).
  - `"ceu": [{"t": 0, "cor": "#c4dcff", "forca": 0.14}, …]` um ponto por segundo; o motor interpola e
    multiplica a cor na imagem com essa força (a mesma conta do 2D, `app/servicos/ceu.py`).
  - `"objetos": [{"imagem": "objeto-bola.png", "acao": "surge|pulo|gira|cai|desliza", "cenario": "rua-dia",
    "palco": true, "ini": 2.0, "fim": 3.1, "ate": 6.0, "x": 0.4, "y": 0.8, "x_final": 0.6, "y_final": 0.8,
    "giro": 0, "giro_final": 0, "altura": 0.18}]`: ficam no chão do cenário; as curvas estão em
    `web/mola.js` (cópia de `app/servicos/mola.py`).
