# Roadmap e fases

!!! info "Estado atual — atualizado em 2026-09-13"
    **Todos os trilhos** — 0/W/A/B/P/N/O/S/T/R e a pós-convergência (C/D/E) —
    estão mesclados na `main` com gate verde: ruff + format ✓ (404 arquivos) ·
    mypy `--strict` ✓ (158 arquivos, zero issue) · **pytest 2127 pass / 14 skip** ·
    **jsdom 969 pass / 0 fail** · `mkdocs build --strict` zero warning. Os números
    foram medidos nesta linha da `main` e se reproduzem com `make check` mais o
    `mkdocs build --strict` — não confie neles de memória, rode. O mesmo
    `examples/counter/app.py` roda ao vivo nos **três** modos (Pyodide no browser,
    WebSocket contra o servidor, e transpilado para JS), e o core é o pacote
    publicado `tempest-core` — o `_core/` vendorado foi removido.

    **Versão do repo: 0.144.0.** A mudança mais nova é o Modo C servir os
    `tempestweb.presets`, compilados do próprio Python — ver
    [Telas prontas](tutorial/presets.md).

    Antes dela, a 0.143.0 trouxe o `tempestweb.ssr_kit`, com
    páginas, componentes, formulários e CSS tipado para HTML renderizado no
    servidor — ver [Kit de SSR](advanced/ssr-kit.md).

    E a 0.142.0, de segurança: o servidor de
    WebPush só envia para endpoints `https://` em endereços públicos — ver
    [WebPush ponta a ponta](examples/webpush-server.md).

    E a 0.141.1, do Modo A: o clique numa
    chave que o rebuild acabou de inserir (o primeiro clique depois de trocar de
    tela) era descartado em silêncio, porque o registro de handlers era refeito a
    partir da cena anterior — ver
    [Solução de problemas](troubleshooting.md#o-primeiro-clique-depois-de-trocar-de-tela-nao-faz-nada-modo-a).

    Antes dela, a 0.141.0, com o boot do Modo A: o cliente sai num bundle único com hash de conteúdo, o `bootstrap.js`
    dispara Pyodide, wheels, payload e `app.py` em paralelo, o `index.html` ganha
    tela de carregamento (`[loading]`) e o build escreve o `immutable.json` que o
    tempest-fastapi-sdk lê para cachear os nomes com hash por um ano — ver
    [Boot e cache do Modo A](advanced/boot.md). Junto entra o payload de boot
    da 0.140.0, que não chegou ao PyPI: bytecode pré-compilado para o Python do
    Pyodide e só os subpacotes que o app alcança — ver
    [O payload de boot do Modo A](advanced/wasm-boot.md).

    Antes dela, a 0.139.0, que o PyPI serve. A diferença mais nova dela é
    a **#221**: o Modo C recusa `Theme(primary=...)`, `Theme(tokens=...)` e todo
    override de cor, com `arquivo:linha`. O `from_seed` já era recusado, mas o
    `Theme(...)` com paleta passava pela checagem de kwarg — o core declara o
    campo — e o construtor JS, que só lê `mode`, descartava o resto: a página
    saía na paleta baseline sem aviso. O Modo C carrega o modo, não a paleta, e
    agora diz isso no build em vez de mentir no pixel.

    Antes dela, a 0.138.0 e a **#216**: o cliente que o `tempestweb gen api` escreve passa no
    `tempestweb check`. O arquivo gerado abre com "do not edit", e mesmo assim
    custava **79 erros de ruff e 72 de mypy** ao dono do projeto — que não pode
    editá-lo; a saída prática era excluir `api/` do gate e perder a checagem de
    tipo exatamente na fronteira com a API. Medido na mesma spec de 9 tags,
    **79 → 0** e **72 → 0**, nos três níveis de strictness e com um call site
    importando o cliente. O emissor passou a fazer o trabalho do formatador
    sozinho (aspas duplas, import só do que usa, `__all__` ordenado, quebra em
    88 colunas na forma do `ruff format`) e a ler propriedade obrigatória com
    `data["x"]` em vez de `data.get("x")`, que tipava `Any | None` e deixava
    `None` dentro de um `str`. Um teste novo gera o cliente de uma spec de
    fixture e roda as ferramentas de verdade sobre ele.

    Antes dela, a 0.137.0:
    o repin em `tempest-core>=0.19.0`, que fecha as **#214** e **#215** — as duas
    moravam no core (tabela sem trilha comum entre as linhas, `AppBar` estourando
    em viewport estreita) e foram consertadas lá, não contornadas aqui: o core
    alimenta o tempestroid também, cujos renderizadores não têm os presets deste
    repo. Medido, o desvio de coluna caiu de 293px para 0px e o botão que ficava
    em `x=341` a 320px voltou para dentro da tela. A composição do `AppBar` no
    Modo C acompanhou, com dois casos novos na matriz de paridade.

    Antes dele, a 0.136.0:
    é que **o Modo C passou a ler o `THEME` que a app declara**. O compilador já
    transcrevia a constante e ninguém a lia: a mesma tela saía legível no Modo B
    e ilegível no C — breadcrumb a 1,20:1, título de seção a 1,02:1, medidos em
    `examples/router-drawer`. Agora o runtime JS instala o tema em volta de cada
    build (o porte do `use_theme`/`current_theme` do core) e marca
    `data-tw-theme` no documento, e um golden gerado do core real prende
    atributo e IR nos **três** modos. No caminho apareceu o irmão menor do
    defeito: o Modo A só marcava o tema no primeiro rebuild, não no mount.

    Antes dela, a 0.135.0 fechou a **#217**: `ThemeMode.SYSTEM` — o modo default
    de `Theme()` e de `Theme.from_seed()`, e o único cuja docstring promete
    seguir a plataforma — resolvia claro sempre, porque `Theme.is_dark()` recebe
    `platform_dark_mode` com default `False` e nenhum chamador do caminho de
    render preenchia. O runtime passou a **fixar** o modo antes do build, a
    partir do `media` que o cliente já reporta, então as duas metades da #148
    saem da mesma decisão nos Modos A e B e a resolução acompanha o SO ao vivo.
    Junto foi um defeito irmão: o evento `media` retornava antes de emitir o
    envelope `theme`, que só saía dentro de `_apply_patches` — e esse não roda
    quando a rebuild não gera patch, que é exatamente o caso de uma troca só de
    cores.

    Antes dela, a 0.134.0: **um app Modo C não precisa mais caber num arquivo**. O emissor
    recusava todo `from X import` fora de `tempest_core`,
    `tempestweb.components` e `tempestweb.native`, então dois arquivos já
    paravam o build. Agora o compilador segue os imports do entrypoint e emite
    um `.gen.js` por módulo do projeto, com re-export explícito, import
    relativo e recusa nomeada para ciclo e para colisão com asset do cliente.

    Isso destrava o que a receita fullstack prometia e nunca tinha sido
    executada em Modo C: o cliente que `tempestweb gen api` escreve — um
    **pacote** — agora compila e roda. Três defeitos independentes o impediam,
    todos fechados aqui: o pacote (acima), `dataclasses.asdict` (liberado em
    bloco no subset, compilava para identificador nu e morria com
    `ReferenceError` no clique) e `response.json_body` (o shim JS emitia só a
    chave de wire `json`, então toda leitura recebia `undefined`). Esse último
    também fazia o `native.sync` reconciliar **zero linha em silêncio** —
    `client/native/sync.js:57` caía no `|| {}` sem um único erro. Vieram junto
    `@classmethod`/`@staticmethod` e `class Erro(Exception)` no subset, e
    `export const` para constante de módulo.

    Antes dela, a 0.133.0 fechou a dívida de campo que a **#209** tinha
    começado: o contrato do core descreve o campo `secure` do `Input` dizendo
    que *"the renderer also offers a visibility toggle ('eye') that reveals the
    text locally without a round-trip to Python"* — e o renderizador DOM só
    escrevia `type="password"`. Agora todo `Input(secure=True)` carrega o olho,
    sem prop nova e sem estado de apresentação no `state` da app, e a **#211**
    fez `leading_icon`/`trailing_icon` serem desenhados nos três widgets que os
    declaram. `Input` e `Dropdown` viraram wrapper — um `<input>` é elemento
    void e um `<select>` só admite `<option>` dentro —, legal porque os dois são
    folha da IR. O `Dropdown` desenha o próprio chevron agora, o que muda a
    aparência de todo `Dropdown` já entregue.

    Antes dela, a #208: o
    `Ctrl-C` no `tempestweb dev` não terminava o processo enquanto uma aba do app
    estivesse aberta — medido, vivo depois de 60 s, e o segundo `Ctrl-C` também
    não resolvia. Duas peças se somavam: o canal de livereload é um gerador sem
    fim parado em `ReloadSignal.wait()`, então a aba mantinha uma resposta HTTP em
    curso que o desligamento gracioso do uvicorn esperava para sempre
    (`timeout_graceful_shutdown` no default é sem limite); e `_serve_dev_static`
    esperava servidor e watcher com `asyncio.gather`, de modo que o
    `watchfiles.awatch` — que só termina por cancelamento — segurava o processo
    depois de o servidor sair. Agora o hub fecha, servidor e watcher se derrubam,
    e o timeout fica limitado: **de "nunca" para 0,3 s**, com o reload intacto.

    A 0.127.0 — a #195 — fechou as duas pendências de `storage`
    que a medição em device da #118 tinha deixado registradas: o keyspace passa a
    ser **por dono** (`storage.configure(owner=...)`), o que também para de deixar
    o `restore()` do `QueryCache` encher a tela de um usuário com resposta de API
    persistida por outro; e uma chamada de `storage` durante o upgrade de outra
    aba deixa de pendurar para sempre, respondendo `blocked`. Fica aberta a
    terceira, de custo (um `indexedDB.open()` por operação), cujo desenho depende
    do `onversionchange` que este trabalho entregou.

    A **#203** acabou com a assimetria entre os dois transportes do Modo B na
    0.130.0: o WebSocket reconectava numa sessão **nova**, então um blip de rede
    de 400 ms zerava o estado do usuário, enquanto o SSE retomava. Nota de
    método que quase passou batido: `setOffline` do Playwright **não derruba**
    um WebSocket já estabelecido — a primeira medição mostrou o estado
    "sobrevivendo" a um reconnect que nunca aconteceu, nos dois códigos. Com um
    proxy TCP que corta as conexões de verdade, a diferença apareceu: código
    anterior volta a **Count: 0**, código novo fica em **Count: 7**.

    A **#202** fechou a outra metade do baseline de a11y na 0.129.0: contraste
    em widget renderizado passou a ser medido em Chromium real (job `contrast`),
    nas mesmas cenas geradas, em light e dark. Achado de método no caminho: medir
    dark trocando `data-tw-theme` numa árvore construída em light reporta 9
    violações e nenhuma é real — o tema tem que entrar na **geração da cena**,
    porque o que o core resolve viaja como style inline. Construídas por tema,
    sobram 2, ambas reais e ambas do `tempest-core`, registradas como exceção com
    dono. Um defeito deste repo saiu junto: o `examples/router-drawer` pintava com
    a paleta escura estática do core sem declarar tema, então entregava breadcrumb
    preto sobre app bar escura (1,19:1) e título quase branco sobre card branco
    (1,01:1 — invisível).

    A #160 está **fechada inteira**. A metade que
    mora neste repo saiu na 0.125.0: um lote que o cliente não conseguiria
    decodificar **falha alto no encoder**, nomeando o campo, e um frame que mesmo
    assim não decodifique reporta a perda e pede resync em vez de sumir. As outras
    duas lacunas eram do `tempest-core` e saíram na **0.18.0**, que este repo pina
    desde a 0.126.0: nenhum modelo do core aceita `nan`/`inf` (eram **68**
    modelos desguardados, não só o `Style`, e limite de um lado só não barrava
    `inf`), e a baseline só avança depois da entrega — `App._rebuild` **e**
    `App.swap_view` commitavam antes, e agora os dois passam por `App._commit`.
    O sintoma deixa de ter caminho: o lote não é construível, não é serializável,
    e um frame ruim é reparado sem a baseline ter andado.

    A última publicada no PyPI é a **0.139.0**, em 2026-10-03 pela tag
    `v0.139.0` — um bump só, a **#221**: o Modo C recusa tema com paleta
    própria. Validada no artefato publicado: venv limpa (Python 3.11) contra o
    índice simples instala `tempestweb[cli]==0.139.0` (que resolve
    `tempest-core` 0.22.0 sozinho), e o `transpile_source` desse wheel recusa
    `THEME = Theme(primary=...)` com `a.py:3` e a mensagem que diz o porquê,
    enquanto `THEME = Theme(mode=ThemeMode.DARK)` segue emitindo
    `new Theme({ mode: ThemeMode.DARK })`.

    A anterior, a **0.138.0**, saiu em 2026-09-13 pela tag
    `v0.138.0` — um bump só, a **#216**: o cliente que o `tempestweb gen api`
    escreve passa no `tempestweb check`. Validada onde importa, no artefato
    publicado: venv limpa contra o índice simples instala
    `tempestweb[server,cli]==0.138.0` (que resolve `tempest-core` 0.19.0
    sozinho), o `gen api` desse wheel gera os 29 arquivos da mesma spec de 9
    tags, e sobre eles `ruff check` responde *All checks passed*,
    `ruff format --check` responde *29 files already formatted* e
    `mypy --strict` sobre o cliente **mais um call site** responde *no issues
    found in 30 source files*.

    Antes dela, a **0.137.0** saiu no mesmo dia pela tag `v0.137.0` e carregou
    sete bumps — a tag antes dela era a `v0.130.0`.
    **0.131.0 a 0.134.0:** o `Input(secure=True)` ganhou o olho que o contrato
    do core prometia (#209), `leading_icon`/`trailing_icon` passaram a ser
    desenhados nos três widgets que os declaram (#211), e um app Modo C deixou
    de precisar caber num arquivo — com isso o cliente que `tempestweb gen api`
    escreve compila e roda em Modo C. **0.135.0 (#217):** `ThemeMode.SYSTEM` —
    o modo default de `Theme()` e de `Theme.from_seed()` — resolvia claro
    sempre, porque `Theme.is_dark()` recebe `platform_dark_mode` com default
    `False` e nenhum chamador do caminho de render preenchia; o runtime passou a
    fixar o modo antes do build, nos Modos A e B juntos. **0.136.0 (#206):** o
    Modo C passou a ler o `THEME` declarado, com um golden gerado do core real
    prendendo atributo e IR nos três modos. **0.137.0 (#214, #215):** o piso
    subiu para `tempest-core>=0.19.0`, que dá trilha compartilhada às colunas da
    tabela e faz a `AppBar` empilhar em viewport estreita.

    Validada em venv limpa contra o índice simples: `tempestweb[server,cli]==0.137.0`
    resolve `tempest-core` 0.19.0 sozinho, expõe `resolve_platform_theme`, empilha
    a `AppBar` a 320px, e o wheel carrega os 18 módulos de `client/transpile`. Um
    app Modo C buildado com esse wheel monta em Chrome real com
    `data-tw-theme="dark"`, fundo `rgb(20, 18, 24)`, clique real incrementando o
    estado e console limpo.

    O que segue **aberto** é a **#216** (o cliente que `gen api` escreve não passa
    no `tempestweb check`: 79 erros de ruff medidos na 0.137.0) e a **#221** (o
    Modo C segue o `mode` do tema mas ignora o token set, então paleta declarada
    por `from_seed` não pinta lá).

    A release anterior, a **0.130.0**, saiu em 2026-09-02 carregando três bumps
    — a tag anterior era a `v0.127.0`.
    **0.128.0 (#201):** o job Lighthouse do PWA Gate nunca auditou uma página, e
    por baixo do duplo soft-fail estava o motivo real — o Lighthouse 12 removeu a
    categoria `pwa`, então 6 dos 7 audits assertados não existem num relatório
    moderno. Trocado por `scripts/pwa-audit.mjs`, que dirige Chromium sobre o
    artefato buildado e reprova de verdade. **0.129.0 (#202):** contraste em
    widget renderizado passou a ser medido no DOM pintado, em light e dark (job
    `contrast`); o achado de método foi que o tema tem que entrar na **geração da
    cena**, porque medido do jeito errado ele reporta 9 violações e nenhuma é
    real. **0.130.0 (#203):** o WebSocket do Modo B retoma a sessão no reconnect,
    como o SSE já fazia — medido com o socket cortado de verdade, o contador
    volta em 7 em vez de 0.

    Validada na época em venv limpa contra o índice simples:
    `tempestweb[server]==0.130.0` retoma a sessão (`Count: 7`) e
    `ws_resume_seconds=0` devolve o comportamento antigo (`Count: 0`).

    A anterior, a **0.127.0**, saiu em 2026-08-29 e fechou a #195 inteira: o keyspace do `storage` passou a ser
    por dono, uma chamada durante o upgrade de outra aba deixou de pendurar
    (código `blocked`), e o banco passou a ser aberto **uma vez** em vez de uma
    vez por operação — medido em Chrome real, 10 operações caíram de 10 opens
    para 1, e 50 escritas de 24 ms para 12 ms. Com ela as três pendências que a
    verificação em device da #118 tinha registrado estão fechadas.

    A anterior, **0.126.0**, saiu no mesmo dia pela tag
    `v0.126.0` — o tag anterior era `v0.124.0`, então a release carregou dois
    bumps de uma vez: **0.125.0** — a metade da #160 que mora neste repo, com o
    encoder recusando payload não-finito pelo `encode_wire` e a decodificação
    virando responsabilidade do transporte (`client/wire.js`), que reporta a perda
    e pede um resync por sequência de frames ruins; **0.126.0** — o piso sobe para
    `tempest-core>=0.18.0`, que fecha a outra metade.

    A release anterior, **0.124.0**, saiu em 2026-08-27 carregando três bumps:
    **0.122.0** — `CompactPredictor` lê `.tmc` em Python de stdlib, entregando
    inferência tabular sem os 13,96 MB do `onnxruntime-web`, e o artefato Modo A
    passa a levar os sete subpacotes que uma app importa pelo nome;
    **0.123.0** — o `storage` dos Modos A e B grava de verdade no IndexedDB (caía
    no `localStorage` em silêncio, com o codec respondendo `supported=True` sem
    comprimir nada); **0.124.0** — a poda de subscription do WebPush por
    `410`/`404` chega ao serviço, com `timeout` no envio e o `pywebpush` fora do
    event loop.

    Legenda de status: **✅** mesclado e com gate verde · **🔶** implementado mas
    pendente de **verificação real** (browser/device — ver
    `docs/agents/device-verification.md` e `docs/agents/reports/NOTES-T*.md`) ·
    **⬜** não iniciado. **Toda fase de todo trilho abaixo está ✅, com uma
    exceção: P2 fica 🔶** — e não pelo Background Sync, que foi medido em Chrome
    com a aba fechada na 0.110.0, mas pelo **Periodic Sync**, que é
    permission-gated (o Chrome não concede a um harness). Nada está ⬜.

    As duas pendências de alto nível que este bloco carregava fecharam.
    **Trilho 0 fase 2:** o tempestroid também pina o `tempest-core`, com suíte de
    conformância Qt↔Compose própria (verificado 2026-08-23). **Verificação ao vivo
    device-dependente:** o placar de `docs/agents/device-verification.md` está
    **8/8 ✅** — geolocation, clipboard, `storage`, câmera (câmera virtual do OBS
    dirigida por CDP), Background Sync com a aba fechada, WebPush no worker,
    WebPush contra o **FCM real** e Web Audio. Quatro dessas medições **acharam
    defeito** que o gate verde não pegava, e três delas viraram as 0.122.0 →
    0.124.0. O resíduo que este bloco carregava — a auditoria **PWA ao vivo** (P4)
    — fechou na 0.128.0, e fechou achando um defeito maior do que o registrado: o
    job não estava só desligado, ele assertava audits que **o Lighthouse 12
    removeu junto com a categoria `pwa`**. Trocado por `scripts/pwa-audit.mjs`,
    que dirige Chromium sobre o artefato buildado e reprova de verdade.

!!! note "Histórico — a lacuna CLI ↔ engine (junho de 2026, fechada)"
    Fica registrado porque a **causa** ainda é uma armadilha viva deste repo, não
    porque o defeito exista: em 2026-06-11 os **engines** dos dois modos passavam
    unit/jsdom e a **costura CLI ↔ engine nunca havia sido feita**.
    `tempestweb build`/`run`/`dev` emitiam entrypoints **stub** — o `server.py` do
    Modo B levantava `NotImplementedError("B0...")`, o `bootstrap.js` do Modo A
    fazia `throw "A3: Pyodide bootstrap..."` e não existia loader Pyodide. Cada
    track havia validado só os próprios testes, contra stubs (MANIFEST:
    "integração no merge"), então **suíte verde inteira e nenhum app rodando** era
    um estado alcançável. É o mesmo padrão que voltou depois no `storage` caindo
    no `localStorage` e no `410 Gone` que só existia contra sender fake: teste que
    exercita o dublê, não a costura.

    **Modo B, resolvido** (`feat/integrate-server-cli`): `build --mode server`
    passou a emitir `server.py` real (via `create_app`) + `index.html` que monta o
    cliente por WebSocket, e `tempestweb run --mode server` a subir uvicorn de
    verdade. Verificado no browser: o counter renderizou por WS e +/- atualizaram
    a contagem pelo round-trip evento → WS → reconcílio → patch → DOM. Junto veio
    o fix de serialização (`Style` Pydantic lowerado no path de runtime) e o
    `mount()` com node inicial diferido para o Modo B.

    **Modo A, resolvido** (`feat/integrate-wasm-cli`): `build --mode wasm` passou
    a emitir `bootstrap.js` real, que carrega Pyodide + `pydantic`
    (`loadPackage`), desempacota o pacote `tempestweb` + `app.py` na FS virtual e
    monta o cliente por bridge in-process. Verificado no browser: Python rodando
    na aba, +/- por reconciliação in-process, zero-network — **de-risk A0 provado,
    não só pesquisado**. Junto veio o refactor que deixou o import do Modo A livre
    de Starlette (`transports/__init__` lazy nos transportes de Modo B).

    O que era pendência ao lado disto também fechou: `A2` (handler async com
    `await` ao vivo), Trilho 0 fase 1 e fase 2, e o Trilho E (7/7 ao vivo). O
    estado de hoje está no bloco acima.

O desenvolvimento segue um pré-requisito, trilhos compartilhados e dois trilhos de
execução. **Trilho 0** extrai o `tempest-core` do tempestroid. **Trilho W** é o
renderizador-folha web (cliente JS puro), compartilhado pelos dois modos.
**Trilho A** é o **Modo WASM** (Pyodide, Python no browser) — construído primeiro.
**Trilho B** é o **Modo servidor** (FastAPI + WebSocket/SSE) — depois. **Trilho P**
é a camada **PWA / Offline-first / WebPush**. **Trilho N** são as **capacidades
`native/`** (http, audio, share, geo, clipboard, storage) expostas como awaitables.
**Trilho O** é **observabilidade/produção** (telemetry, logger, error boundary,
feature flags, auth). N/O/P são compartilhados pelos dois modos. O plano completo
está em [Plano de design](plan.md).

> Paridade com o `tempest-react-sdk`: o SDK React já entrega em produção — testado
> — todo o conjunto de **capacidades de plataforma** (http/sse/ws/push/sw/offline/
> audio/share/telemetry/feature-flags/auth). O tempestweb herda esse conjunto na
> abordagem "pythônica": componentes vêm do `tempest-core`; as capacidades viram
> `native/` (awaitables) + `transports/` + provedores de produção. App
> **instalável** (PWA), **offline-first** (service worker + app-shell + IndexedDB),
> push por **SSE** e **WebPush** são metas de primeira classe, não polimento. O
> Modo A é o alvo natural de PWA (Python no browser, offline após o load); o Modo B
> ganha install shell + push do servidor.
>
> Decisões herdadas do React SDK: padrão **adapter** (telemetry/feature-flags —
> troca o backend sem tocar a app), divisão **cliente faz o browser-flow / servidor
> é dono do endpoint** (WebPush), **idempotency key + retry** em toda mutation
> (base do replay offline).

## Trilho 0 — `tempest-core` (pré-requisito)

| Fase | Escopo | Status |
|---|---|---|
| 0.0 | Extrair IR/reconciliador/estado/estilo/widgets/validators para o pacote `tempest-core`; tempestroid passa a depender dele | ✅ **fase 2 fechada** (verificado 2026-08-23): **tempestweb** pina `tempest-core>=0.15.0` sem `_core/` vendorado; **tempestroid** pina `tempest-core>=0.11.0`, também sem core vendorado, e tem suíte de conformância Qt↔Compose própria (`tests/conformance/test_conformance.py` — goldens dos **dois** tradutores de `Style`, paridade de cobertura campo a campo e tripwire das divergências intencionais de widget; 234 testes verdes). O core tem dois consumidores de fato, que era o ponto |
| 0.1 | Extrair extras de paridade (navigation, theme, i18n, animation, forms, lists) sob demanda da web | ✅ (o pacote já carrega navigation/theme/i18n/animation/forms/lists — incluídos no core extraído) |

!!! warning "Guarda do Trilho 0"
    A extração só fecha com a suite completa do tempestroid — **incluindo a
    conformância Qt↔Compose** — verde após a troca do core interno pelo pacote.

## Trilho W — cliente JS (renderizador-folha web)

JavaScript **puro**: sem TypeScript, sem framework, sem etapa de build. Compartilhado
pelos Modos A e B.

| Fase | Escopo | Status |
|---|---|---|
| W0 | Fundação do repo: pacote, ferramental, `tempestweb --help`, dep em `tempest-core` | ✅ (dep `tempest-core` real desde `feat/adopt-tempest-core`; `_core/` vendorado removido) |
| W1 | Aplicador de patches no DOM (insert/remove/update/reorder/replace), testado com jsdom | ✅ |
| W2 | Tradutor `Style → CSS` (flexbox + box model + tipografia) | ✅ |
| W3 | Captura de eventos + interface de transporte (`sendEvent`/`onPatches`) | ✅ |

## Trilho A — Modo WASM (Pyodide) — primeiro

| Fase | Escopo | Status |
|---|---|---|
| A0 | **De-risk crítico:** `tempest-core` + `pydantic` rodando no Pyodide; reconciliador produz patches no browser | ✅ ao vivo (Pyodide v314, pydantic carrega, counter no browser — 2026-06-11, branch `feat/integrate-wasm-cli`) |
| A1 | Transporte WASM (FFI Pyodide): patches Python→DOM, eventos DOM→Python; `counter` 100% no browser | ✅ ao vivo (Playwright: +/- zero-network in-process) |
| A2 | Loop async no browser: handler `async` com `await` atualiza a UI sem travar a aba | ✅ ao vivo (branch `feat/wasm-async-a2`: example `async_demo`, MutationObserver capturou `loading…`→`done` num clique, aba sem travar) |
| A3 | `tempestweb build --mode wasm`: saída estática (Pyodide + wheel do core + `app.py`) | ✅ |
| A4 | `tempestweb dev` (modo A): watcher + reload da aba (hot restart) | ✅ (via T5 devserver) |
| A5 | `native/` web (modo A): primeiro backend das capacidades — geolocation, clipboard, notifications, storage como awaitables. Conjunto completo detalhado no **Trilho N** | ✅ (consolidado no Trilho N) |

## Trilho B — Modo servidor (FastAPI + WS/SSE) — depois

| Fase | Escopo | Status |
|---|---|---|
| B0 | Host FastAPI + tempest-fastapi-sdk com endpoint WS; patches iniciais ao conectar | ✅ ao vivo (counter por WS no browser, 2026-06-11) |
| B1 | Transporte WebSocket (Python + JS); `counter` por WS — **mesmo `app.py` do Modo A** | ✅ ao vivo (Playwright, round-trip +/- verificado). **Reconnect** com backoff exponencial + jitter (`backoffDelay`), buffer de saída **só de `event`** (frames connection-scoped — `native_result`/`native_event` — não são bufferados p/ não agir em id morto no servidor fresco; cap + drop-oldest logado) drenado no reopen, hook `onReconnect`; listeners do socket velho removidos + guard contra timer de reconnect duplo — paridade de resiliência com o SSE (que herda o reconnect do `EventSource`). **Resume de sessão entregue na v0.130.0 (#203)**: o cliente carrega um id estável na URL do socket (`?session=<id>`) e o servidor retoma a sessão em vez de construir uma nova, reusando o mecanismo que o SSE já tinha — dono por principal (o id viaja numa URL e não autoriza nada sozinho), takeover por geração (o socket velho desenrolando não derruba a sessão recém-retomada) e janela de expiração para sessão órfã. Medido em Chrome real, com o socket cortado por um proxy TCP: antes o contador voltava de 7 para **0**, agora fica em **7** |
| B2 | Sessão e ciclo de vida por conexão (connect=mount, disconnect=unmount, cancelamento de tasks) | ✅ |
| B3 | `native/` split cliente/servidor (camera/geo no cliente, proxiados por WS) | ✅ (`ProxyBridge` + split documentado em T4) |
| B4 | `tempestweb dev` (modo B): reload do servidor + push aos clientes | ✅ (via T5 devserver) |
| B5 | **Transporte SSE:** patches servidor→cliente via `EventSource`; eventos cliente→servidor via HTTP POST. `transports/sse.py` + `transport-sse.js`, mesma interface do W3. Reconnect exponencial (até 10 tentativas), heartbeat `ping`, `namedEvents`, `withCredentials` p/ cookie-auth — paridade com `createEventStream` do React SDK. Alternativa ao WS para infra que bloqueia WebSocket | ✅ |

## Trilho P — PWA / Offline-first / WebPush (compartilhado)

Camada instalável e offline, compartilhada pelos dois modos. Depende do cliente
(W3) e do empacotamento (A3 para o app-shell WASM). O service worker (P1) é
pré-requisito do WebPush (P3). Paridade com o `tempest-react-sdk`.

| Fase | Escopo | Status |
|---|---|---|
| P0 | **Manifest + ícones:** `tempestweb build` emite `manifest.webmanifest` (`display: standalone`, `theme_color`, `start_url`, ícones maskable). App instalável ("Add to Home") + hook `beforeinstallprompt` com **soft pre-prompt** (pede em contexto, não a frio). Lighthouse "installable" verde | ✅ ao vivo wasm (branch `feat/wire-pwa-build`: build emite manifest+ícones, linkado no index.html, `validate_installable`=[] + standalone confirmado no browser). **Install UX** (adotado do famachapp): `state.method` classifica native/ios/manual, cooldown de recusa (`recordInstallDecline`/`canPromptInstall`, 7 dias) e `post-install-redirect.js` (overlay pós-`appinstalled`). Manifest inclui `launch_handler: focus-existing` (reusa janela aberta) + `display_override` (adotado do famachapp) em ambos emissores (JS + Python) |
| P1 | **Service worker + app-shell (base offline-first):** SW registrado faz precache do shell — cliente JS sempre; no Modo A também Pyodide + wheel do core + `app.py`. Cache-first no shell; app abre **offline após o 1º load**. Resolve o cold-start do bundle WASM. Inclui **update lifecycle**: detectar nova versão → prompt "recarregar", `skipWaiting`/`clientsClaim`, limpar caches antigos no `activate` — paridade com `registerServiceWorker({onUpdate})` + `skipWaiting`/`unregisterAll` do React SDK | ✅ ao vivo wasm (build injeta precache+versão no sw.js, registra como module worker; Playwright: SW ativa, precache 13 assets, **server down → shell serve do cache**). Pyodide same-origin resolvido: `tempestweb build --offline` (e `run --offline`) vendora runtime + wheels do core em `pyodide/`, aponta o bootstrap pra cópia local e inclui tudo no precache → boot 100% offline (`vendor_pyodide`, `test_wasm_offline_build_vendors_and_precaches_pyodide`) |
| P2 | **Offline-first em runtime:** store local **IndexedDB owner-scoped por domínio** (`put/bulkPut/get/list/update/updateMany/delete/clear/count`, paridade com `createOfflineStore`) p/ dados/estado/rascunhos/histórico SSE; `navigator.storage.persist()` p/ não ser despejado; estratégias por recurso (stale-while-revalidate p/ assets, network-first p/ dados); fila de mutations offline + **Background Sync** (replay com a aba fechada) + replay no reconnect (Modo B); banner online/offline ligado ao `ConnectivityEvent` do core | 🔶 (store/sync testados em jsdom; **SW drena a fila sozinho** via import estático de `store/sync.js` no evento `sync` (auto-registrado no enqueue) **e** `periodicsync` (opt-in do app via `native.bgsync.register_periodic` com tag `tw-offline*` — Periodic Sync é permission-gated) — não só pinga clientes; fallback pro replay-por-cliente se o drain falhar; replay com política compartilhada: **dead-letter** de poison message (max-attempts) + **lane de conflito** (409), fila nunca trava; `isCacheable` não cacheia 4xx/5xx/opaque, cap por ordem de inserção no runtime cache, **fallback de navegação offline** pro shell, `persistStorage()` no build da fila. **Banner online/offline** (`connectivity-banner.js`, ligado ao `ConnectivityEvent` via `network.js`) **auto-montado nos 3 shells** (wasm/server/transpile), idempotente por documento. **Read-side delta-sync** (adotado do famachapp/`tempest-react-sdk`): `pull.js` (`createPull` watermark+cursor+single-flight, `mergeRemoteInto` LWW+tombstone+guard de pending, `createWatermark`), `sync-status.js` (`createSyncController` push+pull + store observável phase/pending/lastSyncedAt) e `sw-bridge.js` (SW→página: `OFFLINE_PULL` reconcilia com o token da página). **Exposto ao Python** via `native.sync` (`configure`/`now`/`status`/`watch` streaming) — bridge auto-wired na 1ª config. **Cache de binário grande** (`asset-cache.js`: `ensureCached` dedup in-flight + `syncAssets` manifest de versão → `refreshed` p/ resetar sessão, adotado do model-sync do famachapp). Corrida SW-drain × replay da página é coberta só por idempotência (double-send seguro). Background Sync **real com aba fechada medido em Chrome** na 0.110.0: 2 mutações replicadas 1,01 s após fechar a aba, 3 ms após o reconnect, fila vazia — antes disso o `import()` dinâmico do worker era proibido por spec e todo sync caía no fallback; Periodic Sync segue exigindo permissão → verificação manual) |
| P3 | **WebPush Notifications:** VAPID via `tempest-fastapi-sdk[webpush]`; **cliente faz o browser-flow** (`subscribe`/`unsubscribe`/`isSubscribed`, permissão, `isPushSupported`), **servidor é dono do endpoint** (callbacks subscribe/unsubscribe → store de subscriptions por usuário/tópico, limpa `410 Gone`, rotação de chave); SW: `installPushHandler` + `installNotificationClickHandler` (**actions** + clique → `DeepLinkEvent` do core) + **Badging API**; `native/` expõe `notifications.subscribe()` como awaitable; envio server-side (pywebpush). Funciona com a aba fechada. **`pushsubscriptionchange`** (adotado do gap do famachapp): SW re-subscreve com a chave da própria oldSubscription e re-POSTa pra `/webpush/subscribe` (sem chave armazenada/injetada; fallback = notifica clientes) — rotação/expiração de VAPID não quebra push em silêncio. **Supressão de auto-notificação** (adotado do famachapp): o `subscribe()` grava o endpoint ativo (`getActivePushEndpoint`) e a fila carimba `X-Push-Endpoint` em cada mutação, pro servidor não notificar o próprio device que fez a mudança | ✅ (medido 2026-08-27 contra o **FCM real**, com a aba fechada: subscribe devolve endpoint `fcm.googleapis.com/fcm/send/…`, `pywebpush` responde **201** em ~1,0 s e o worker mostra a notificação com zero páginas abertas; chave VAPID trocada → **403**; subscription cancelada → **410 Gone**. **Achou defeito**: o `410` nunca chegava ao `SendOutcome` — o serviço só capturava o `WebPushError` próprio e o `pywebpush` levanta `WebPushException`, então a limpeza de endpoint morto nunca rodou em produção, só contra os senders fake dos testes. Corrigido; o `total` do store agora cai de 2 para 1 sozinho. `pushsubscriptionchange` exercitado no worker real (evento sintético, `subscribe()` de verdade): re-subscreve com a chave da `oldSubscription`, ganha endpoint novo e re-POSTa `/webpush/subscribe` — 200 no servidor, com a aba fechada) |
| P4 | **Gate PWA no CI:** auditoria de instalabilidade + offline em Chromium real, teste de SW (precache/update), teste de push end-to-end (subscribe → envio → notificação). Trava o merge | ✅ (v0.128.0 — #201). O job **Lighthouse** que a fase pedia nunca auditou uma página: `continue-on-error` + `\|\| echo soft-fail` sobre um `staticDistDir` que nenhum passo construía — e, por baixo disso, o Lighthouse 12 **removeu a categoria `pwa`**, então 6 dos 7 audits assertados não existem num relatório moderno (medido na 12.1.0). `scripts/pwa-audit.mjs` mede o que a fase queria — manifest servido, ícone com o tamanho que declara, worker **controlando** a página, reload offline que pinta — e é blocking. O `push-e2e` continua soft, com o caminho medido à mão contra FCM real |
| P5 | **Extras de manifest (valor de produto):** `shortcuts`, `share_target` (recebe conteúdo compartilhado), file handlers. Pareia com `native/share` (Trilho N) | ✅ |

!!! note "PWA por modo"
    **Modo A** é o alvo pleno: instalável + offline real (Python roda no browser,
    sem servidor após o load). **Modo B** ganha install shell + WebPush; o offline
    é parcial (precisa do servidor para reconciliar), então P2 cobre fila/replay de
    eventos no reconnect. P0/P1/P3/P4 são compartilhados; P2 tem ramo por modo.

!!! warning "Limitações de plataforma + segurança"
    **iOS/Safari:** WebPush exige a PWA **instalada** (Safari 16.4+, `display:
    standalone`, via APNs); **Background Sync não existe** no Safari — o replay cai
    no reconnect com a aba aberta (P2). Detectar e degradar com elegância.
    **VAPID/segredos:** chaves VAPID e credenciais de push vivem como env/secret,
    **nunca** commitadas.

## Trilho N — capacidades `native/` (compartilhado)

Adaptadores de Web API expostos como **awaitables tipados** em Python. Dois
backends por capacidade: **Modo A** chama a Web API direto (FFI Pyodide); **Modo
B** proxia por um round-trip (WS/SSE) — a API Python é idêntica. Cada capacidade
espelha um módulo de plataforma do `tempest-react-sdk`. Expande o A5 (que só
listava geo/clipboard/notifications/storage).

| Fase | Escopo | Status |
|---|---|---|
| N0 | **http:** `native.http` com cliente tipado — `retry`, `generate_idempotency_key`, upload com progresso, `poll`. **Idempotency key + retry são a base do replay offline** (P2). Modo A: `fetch`/httpx-pyodide; Modo B: httpx no servidor | ✅ |
| N1 | **audio:** `await audio.play(src, volume=...)` — chime de notificação/sucesso. Autoplay bloqueado até a 1ª interação (resolve com `None`); pareia com WebPush (P3) | ✅ |
| N2 | **share:** `await share(title, text, url, files=...)` + `is_share_supported()`, com fallback gracioso (clipboard). Pareia com `share_target` (P5) | ✅ |
| N3 | **geolocation / clipboard / storage:** awaitables; `storage` por cima de IndexedDB (P2). Migra o conteúdo do A5 pra cá | ✅ (geo e clipboard medidos em Chrome real 2026-08-23 — geo: concedida → `located` na posição injetada, negada → `error: permission_denied`, e volta a localizar; clipboard: conteúdo lido de volta do sistema. **`storage` medido 2026-08-27 e a medição achou defeito**: `browserDeps()` não injetava `deps.store`, então Modos A e B caíam no fallback de `localStorage` — `indexedDB.databases()` vazio, 142.890 caracteres crus no `localStorage` e o codec `deflate` respondendo `supported=True` sem comprimir nada. Corrigido; agora o mesmo app grava em `tempestweb@1`, `localStorage` vazio, `bulk` de 142.890 caracteres em **10.276 bytes** deflated, sobrevive ao reload (`intact=True`) e some no `remove()` de tudo. Quota reportada: 10,7 GB contra os ~5 MB do `localStorage`) |
| N4 | **camera / mídia:** captura no cliente; no Modo B proxiada por WS (foto volta tipada). Herda o B3 | ✅ (medido 2026-08-27 com a **câmera virtual do OBS**, dirigindo o Chrome do Windows por CDP a partir do WSL: `capture()` devolve `Photo` tipado — `image/jpeg`, 2560×1080, 22.772 chars de base64, `ref=blob:tw:1` — em **72 ms**; `include_bytes=False` devolve só o `ref`, com os pixels no cliente; `CameraPreview.on_frame` entrega 12 frames com gaps de **242–264 ms** contra os 250 ms declarados; permissão negada levanta `permission_denied` e o app reporta em vez de travar. Esclareceu de quebra que `CameraFrameEvent.data` no browser é **JPEG**, não o RGB cru que a docstring do core descreve — agora escrito em `docs/advanced/capabilities.md`) |

## Trilho O — observabilidade / produção (compartilhado)

Provedores de produção, todos com **padrão adapter** (interface mínima, troca o
backend sem tocar a app) herdado do `tempest-react-sdk`. Servidor reusa o
`tempest-fastapi-sdk` onde houver (JWT, e-mail, métricas).

| Fase | Escopo | Status |
|---|---|---|
| O0 | **telemetry:** provedor + adapters (console / Sentry / PostHog). Instrumenta eventos de SW, push (subscribe/entrega), replay offline, erros | ✅ |
| O1 | **logger:** `create_logger` com sinks plugáveis (console + custom); níveis tipados | ✅ |
| O2 | **error boundary:** captura erro de render → fallback visual + hook de report (liga no telemetry). Complementa o rollback de state que o core já faz | ✅ |
| O3 | **feature flags:** provedor + adapters (InMemory p/ dev → GrowthBook / LaunchDarkly). `is_enabled(key)` / `get(key, default)` / `on_change` | ✅ |
| O4 | **auth (cliente):** store de auth + guarda de rota, `decode_jwt` / `is_jwt_expired`, fila de refresh; OAuth. Servidor reusa `JWTUtils` do `tempest-fastapi-sdk` | ✅ |

## Trilho S — segurança & produção (hardening rumo ao profissional)

!!! success "Estado — produção-ready, S0 a S11 fechados"
    Os modos **estáticos** (A/WASM e C/transpile) são **produção-ready** por
    construção: bundle de CDN, superfície de servidor ~zero. O **Modo B
    (servidor)** se endurece via `create_app(..., security=SecurityConfig(...),
    metrics=...)`: auth gate, CORS + checagem de `Origin` no upgrade do WS,
    `max_connections`/`max_message_bytes`/rate-limit por IP, headers de segurança,
    verificação de JWT, `/health` e `/metrics` — com deploy de referência (Docker
    + nginx TLS/WS + sticky, gerado por `tempestweb deploy`).

    **As doze fases (S0–S11) estão ✅**, incluindo as quatro que este bloco listava
    como 🔶 e como "enhancement": S4 ganhou o `RedisSessionRouter` (roteia o
    inbound do SSE por pub/sub, dispensa sticky), S8 ganhou log estruturado por
    sessão + tracing OTel por adapter, e S9/S10 viraram gates de CI que travam o
    merge — gate de perf, `docs/stability.md`, matriz de browsers, baseline de
    a11y medido por axe-core e o wire-contract congelado em `tempestweb.contract`.

| ID | Escopo | Status |
|---|---|---|
| S0 | **Auth gate no servidor (Modo B):** `create_app(..., security=SecurityConfig(authenticate=...))` valida credencial no handshake WS/SSE antes de montar a sessão; recusa = WS `1008` / HTTP `401`. Builders `token_authenticator` (X-Token, tempo constante, vazio=off) e `jwt_authenticator` | ✅ (v0.41.0; `tempestweb/server/security.py`, 16 testes, `docs/security.md`) |
| S1 | **CORS + allowlist de origem:** `SecurityConfig(allowed_origins=[...])` liga `CORSMiddleware` (HTTP/SSE) + checa `Origin` no upgrade do WebSocket (WS não respeita CORS) | ✅ (v0.41.0) |
| S2 | **Limites & anti-DoS:** `max_connections` (teto WS+SSE) + `max_message_bytes` (POST SSE `413`) + `max_connections_per_minute` (flood por IP, `1013`/`429`, janela deslizante). Conexão morta ceifada pelo ping do uvicorn; idle-timeout **não** imposto de propósito (desconectaria usuário legítimo ocioso) | ✅ (v0.46.0 — cap + payload + rate-limit por IP) |
| S3 | **Verificação server-side de JWT:** `verify_jwt(token, key)` (assinatura + `exp`, extra `[auth]`) + `jwt_authenticator`, ao lado do `decode_jwt` client-side | ✅ (v0.41.0) |
| S4 | **Escala horizontal (Modo B):** `/health` (readiness ligada ao cap) + WS escala sem sticky (auto-contido) + **`RedisSessionRouter`** roteia inbound do SSE por Redis pub/sub (dispensa sticky), plugável via `create_app(..., sse_backend=...)`; `tempestweb deploy --no-sticky` gera o nginx round-robin | ✅ (v0.43.0 + v0.49.0 Redis backend) |
| S5 | **Deploy profissional:** **`tempestweb deploy`** gera `nginx.conf` parametrizado (porta do config, `--server-name`, `--tls`, `--replicas`) + `Dockerfile` (+`HEALTHCHECK`) + `docker-compose.yml` + `DEPLOY.md`. Também `examples/deploy/` de referência + guia `docs/deploy.md` (PT+EN) | ✅ (v0.43.0 + v0.48.0 CLI generator) |
| S6 | **Headers de segurança + auditoria XSS:** `SecurityConfig(security_headers/hsts/content_security_policy)` adiciona `X-Content-Type-Options`/`Referrer-Policy`/`X-Frame-Options`/HSTS/CSP via middleware. **Auditoria XSS: cliente é seguro por construção** — zero `innerHTML` em todo `client/`; patcher usa `textContent`+`setAttribute` | ✅ (v0.42.0; CSP é opt-in explícita por causa dos módulos inline do shell) |
| S7 | **Supply chain & política:** `SECURITY.md` (report privado + modelo de segurança) + job `pip-audit` no CI + `.github/dependabot.yml` (pip/actions/npm semanal). Pins formais de versão ficam a critério do app | ✅ (v0.43.0 + v0.47.0) |
| S8 | **Observabilidade de servidor:** `create_app(..., metrics=True)` monta `GET /metrics` (Prometheus) com os contadores de conexão **e** o histograma de latência evento→patch; `observability=ServerObservability(...)` liga log estruturado por sessão (JSON, com o id que o trace também carrega) e tracing OpenTelemetry por adapter — default inerte, sem import da lib | ✅ |
| S9 | **Perf & carga:** gate de regressão no CI (`benchmarks/perf_gate.py` — escala do build/diff, patch mínimo, custo calibrado e throughput de sessão), throughput do Modo B (`bench_ws_throughput.py`) e cold-start do Modo A medido em browser real por job agendado (`bench_cold_start.mjs`) | ✅ |
| S10 | **Rumo a 1.0:** `docs/stability.md` (PT+EN) — contrato de superfície pública + política de depreciação, matriz de browsers (A/B/C), baseline de a11y **medido** (gate axe-core que trava o merge, sobre cenas geradas dos exemplos) e **wire-contract congelado** (`tempestweb.contract`: versão própria + digest de forma) | ✅. Desde a v0.129.0 (#202) o baseline tem **dois** gates: `a11y` (estrutura, jsdom) e `contrast` (`color-contrast` sobre o DOM pintado, Chromium real, light **e** dark). O segundo fechou a única regra que o primeiro desligava — e que estava delegada a uma camada Lighthouse que nunca auditou nada. Achou dois defeitos no `router-drawer` (1,19:1 e 1,01:1, este invisível) e dois do `tempest-core`, que viraram exceção com dono |
| S11 | **Modo C — contrato do subset:** `docs/stability.md` declara o subset como **contrato estável e fail-loud** (o que está dentro/fora e por quê). Port dos `components` (resolvers em JS) segue como decisão aberta | ✅ (v0.45.0 — contrato documentado; components = decisão futura) |

!!! note "Ordem sugerida"
    Bloco de segurança primeiro (**S0 → S1 → S3 → S2 → S6**) — é o que separa
    "roda" de "seguro em produção". Depois deploy/escala (**S5 → S4 → S8**), e por
    fim maturidade (**S9 → S10 → S11**). Os modos estáticos (A/C) podem ir a
    produção **antes** deste trilho; ele é pré-requisito só para o **Modo B**
    exposto publicamente.

## Trilho T — paridade de capacidades com a plataforma web

Expande o **Trilho N**: cobrir as Web APIs que o browser oferece e que a
biblioteca ainda não embrulha. Mesmo padrão por capacidade — entrada no
`contract.py` (com `mode_c`), facade Python tipada em `tempestweb/native/`,
handler em `client/native/`, entrada no Mode C facade (`client/transpile/
native.js`) quando `mode_c=True`, e testes (conformância `test_native_contract.py`
+ handler jsdom). Todas embrulháveis nos 3 modos (o handler JS roda no browser em
A/B/C); as só-Chromium expõem `is_supported()` + degradação graciosa.

!!! info "Pré-requisito de streaming (T-EV)"
    O `NativeBridge` hoje é **request/response single-shot**. Capacidades de
    **stream** (geolocation `watchPosition`, sensores contínuos, eventos de
    mudança de rede/visibilidade/orientação/bateria) exigem um **canal de eventos
    nativo** Python←cliente. **T-EV** é esse canal; as fases marcadas *(stream)*
    dependem dele. As de leitura única (poll) não dependem e vêm primeiro.

### Tier 1 — alto valor, barato, suporte universal (poll/single-shot)

| Fase | Capacidades | Status |
|---|---|---|
| T1 | **vibration:** `vibrate(pattern)` (`navigator.vibrate`) | ✅ (v0.50.0) |
| T2 | **badge:** `set(count)` / `clear()` (`navigator.setAppBadge`/`clearAppBadge`) — contador no ícone do PWA | ✅ (v0.50.0) |
| T3 | **wakelock:** `request()` → id / `release(id)` (`navigator.wakeLock`) — tela acesa | ✅ (v0.50.0) |
| T4 | **fullscreen:** `enter()` / `exit()` / `state()` (`requestFullscreen`/`exitFullscreen`/`fullscreenElement`) | ✅ (v0.50.0) |
| T5 | **visibility:** `state()` (`document.visibilityState`) — leitura única | ✅ (v0.50.0) |
| T6 | **orientation:** `lock(kind)` / `unlock()` / `state()` (`screen.orientation`) | ✅ (v0.50.0) |
| T7 | **quota:** `estimate()` / `persist()` / `persisted()` (`navigator.storage.*`) — pareia com storage/offline | ✅ (v0.50.0) |
| T8 | **network:** `state()` (`navigator.connection`: `effectiveType`/`downlink`/`rtt`/`saveData` + `onLine`) — leitura única | ✅ (v0.50.0) |
| T9 | **clipboard rico:** `read_image()` / `write_image(data)` (`ClipboardItem`, base64) — estende o grupo clipboard | ✅ (v0.50.0) |

### Tier 2 — média, muito usados

| Fase | Capacidades | Status |
|---|---|---|
| T10 | **speech:** `speak(text, opts)` / `cancel()` (TTS, `SpeechSynthesis`) — single-shot; STT (`SpeechRecognition`) é *(stream)* → T-EV | ✅ (v0.50.0 — TTS + STT `listen`) |
| T11 | **recorder:** `start`/`stop` gravação de áudio/vídeo (`MediaRecorder`) + captura de tela (`getDisplayMedia`) — devolve blob base64 | ✅ (v0.50.0) |
| T12 | **filesystem:** `open_file`/`save_file`/`open_directory` com handles vivos (`showOpenFilePicker`/`showSaveFilePicker`) + OPFS | ✅ (v0.50.0) |
| T13 | **bgsync:** registra Background Sync + Periodic Sync (`SyncManager`) — replay real da offline queue pelo SW | ✅ (v0.50.0) |
| T14 | **webauthn:** `create`/`get` credencial + passkeys (`navigator.credentials`) + **Web OTP** (`OTPCredential`) | ✅ (v0.50.0) |
| T15 | **tabs:** Broadcast Channel + Web Locks — sincronizar entre abas | ✅ (v0.50.0 — broadcast send/receive + Web Locks) |
| T16 | **idle:** Idle Detection (`IdleDetector`) — single-shot state; contínuo *(stream)* → T-EV | ✅ (v0.50.0 — `idle.watch` via T-EV) |

### Tier 3 — nicho / secure-context / maioria só Chromium

| Fase | Capacidades | Status |
|---|---|---|
| T17 | **bluetooth:** Web Bluetooth (`navigator.bluetooth`) | ✅ (v0.50.0) |
| T18 | **usb / serial / hid:** Web USB / Web Serial / Web HID | ✅ (v0.50.0) |
| T19 | **nfc:** Web NFC (`NDEFReader`) | ✅ (v0.51.0 — write + scan via T-EV) |
| T20 | **contacts:** Contact Picker (`navigator.contacts`) | ✅ (v0.50.0) |
| T21 | **payment:** Payment Request API | ✅ (v0.50.0) |
| T22 | **misc UI:** Picture-in-Picture · EyeDropper · Pointer Lock | ✅ (v0.50.0) |
| T23 | **gamepad / midi:** Gamepad API (poll) · Web MIDI (`requestMIDIAccess`) | ✅ (v0.50.0 — gamepad poll+watch, MIDI send+messages) |
| T24 | **webaudio:** Web Audio API — síntese/análise (`AudioContext`), além do play/stop atual | ✅ (v0.112.0 — `sequence` agenda a frase inteira numa chamada, cada passo com envelope, `start_ms` igual = acorde; `stop` corta sem fechar o contexto compartilhado; `levels` streama rms/peak/bands de um `AnalyserNode` sobre o barramento de síntese (`"output"`, sem microfone nem prompt) ou do microfone. **Medido em Chrome:** acorde de 700 ms → `rms 0.365→0.353`, `peak 0.852→0.719`, e `0.000` em t=720 ms quando o release acaba. Grafo de nós arbitrário fica **fora** de propósito: no Modo B poria a rede entre um oscilador e seu ganho) |

### Canal de eventos (pré-requisito das *(stream)*)

| Fase | Escopo | Status |
|---|---|---|
| T-EV | **Canal de eventos nativo:** stream Python←cliente para subscrições contínuas (geolocation watch, sensores, mudanças de rede/visibilidade/orientação/bateria, STT, idle contínuo). Estende o `NativeBridge` com `subscribe`/`unsubscribe` + entrega de eventos (Modo A via callback FFI, Modo B via frame WS/SSE). Desbloqueia os *(stream)* dos Tiers 1–2 | ✅ (v0.50.0) |

!!! note "Ordem sugerida"
    Tier 1 primeiro (barato, universal, fecha a paridade PWA), depois T-EV (destrava
    os streams), depois Tier 2 e Tier 3 por demanda. As só-Chromium (Tier 3) sempre
    entram com `is_supported()` + fallback.

## Trilho R — adoção do `tempest-react-sdk`

O `tempest-react-sdk` resolveu, em React, problemas que este framework também
tem. O que vale trazer é a **lógica**, nunca o hook: aqui o estado é Python, e um
`useX` não tem para onde ir. Cada fase abaixo nomeia o módulo de origem e o que
ficou deliberadamente de fora.

| Fase | Escopo | Status |
|---|---|---|
| R1 | **export:** `Column` + `to_csv`/`to_xlsx` em Python puro, para o `native.file.save` entregar. Cobre os quatro erros clássicos de encoder à mão — separador dentro do campo, aspas no texto, BOM ausente (Excel lê `João` como `JoÃ£o`) e data de XLSX escrita como número cru. Zero dependência: XLSX é `zipfile` + `xml.etree`, e o teste **abre a planilha de volta** para provar que a célula de data é data, não número parecido. **Modos A e B** — o Modo C serve um conjunto fechado de módulos e recusa o import no build. Origem: `src/utils/{csv,xlsx}.ts` | ✅ (v0.114.0 — #176) |
| R2 | **access:** `AccessControl.can()` + leitura de claims do token, para a `view` decidir o que desenhar. Curinga de um nível (`users:*` cobre `users:delete`, não cobre `audit:read` nem `users`), papel desconhecido concede nada, `NO_ACCESS` para deslogado. `unverified_access_from_token` **não** verifica assinatura — o `unverified_` está no nome para aparecer em toda chamada, e um token forjado decodificar está fixado por teste. Construído sobre o `decode_jwt` que já existia em `observability/auth.py`. **Modos A e B** — o Modo C recusa o import no build. Origem: `src/access/` | ✅ (v0.115.0 — #177) |
| R3 | **query:** cache com chave hierárquica (tupla, então prefixo é comparação e não convenção), invalidação por prefixo que **mantém o valor na tela**, single-flight, paginação offset/cursor tipada e mutação otimista com **rollback exato** — `patch` devolve o undo e `optimistic(...)` é o bloco que não deixa esquecer dele. Persistência sobre o `native.storage` que já existe, por Protocol, sem duplicar `client/offline/store.js`. Não substitui o delta-sync do `native.sync`. **Modos A e B**. Origem: `src/query/` | ✅ (v0.116.0 — #175) |
| R4 | **storage (codec):** compressão opcional, **medida antes de decidir** — e a medição mudou a resposta: o IndexedDB **já comprime** o que guarda, então o codec não compete com texto cru e economiza 45–65% do que **sobra**, custando +12 ms/leitura e +76 ms/escrita por MB num aparelho fraco (tabela medida em `docs/advanced/storage-codec.md`). Default `json`, opt-in por `native.storage.configure(codec=...)` — não na fila de mutações, que a própria issue punha fora de escopo. Decodificar está sempre ligado, então ligar/desligar não apaga cache de ninguém. Origem: `src/utils/compressed-storage.ts` | ✅ (v0.117.0 — #180) |
| R5 | **device.profile:** memória, núcleos e heap da máquina do usuário, para qualidade adaptativa. Conexão e cota **não** entram: já são `native.network.state` e `native.quota.estimate`, e repetir daria dois nomes ao mesmo fato no contrato. Todo campo é opcional (as APIs são só-Chromium) e o teste fixa o caminho em que tudo volta `None` — app que lê `None` como "fraco" degrada todo iPhone. Medido em Chrome 150; a medição corrigiu a doc sobre o cap do `deviceMemory`. Fingerprinting fora por escrito. Origem: `src/perf/` | ✅ (v0.118.0 — #179) |
| R6 | **imaging:** comprimir, miniaturar e transformar antes do upload, endereçando o blob por **handle** em vez de reenviar os bytes — no Modo B, mandar bytes faria uma foto de 4 MB atravessar a rede duas vezes só para encolher. Busca binária de qualidade contra orçamento, **limitada**, reportando qualidade, encodes e `within_budget`; orçamento impossível responde em vez de travar. Opção de desenvolvedor é `extra="forbid"`, payload de browser ignora extras. Implementa junto o `blob_id` que o `http.upload` documentava e não resolvia. Medido em Chrome real. Origem: `src/imaging/` | ✅ (v0.119.0 — #174) |
| R7 | **tabular:** inferência sklearn→ONNX no browser, irmã do `vision/`. O **manifesto** (quais features, em que ordem) é o que impede a predição silenciosamente errada — sem ele, `{"idade": 30}` num modelo treinado com `age` lê zero e responde um número plausível e errado. Erros nomeados com as duas metades do typo. Sem numpy (tensor por `struct`); treinar/exportar é passo de build em venv descartável. Medido em Chrome real: **idêntico ao sklearn até 6e-08**. Achou dois defeitos no caminho: `onnx.load` não usava o cache de assets, e export com ZipMap falhava com mensagem que não dizia o porquê. **v1 estreita** — `CompactPredictor` e ordem de provider ficaram para o follow-up #191, que mediu (2026-08-27): o `.onnx` de uma `LogisticRegression` de 30 features tem **660 B**, e o `onnxruntime-web` que o executa tem **13,96 MB** (3,58 MB gzip) — **+43% no gzip** de um artefato Modo A offline, **12×** o artefato Modo C inteiro. Inferência de 3 linhas: **0,1 ms**. Ou seja: **o default `["wasm"]` fica** (a EP WebGPU exige o runtime jsep, 2,9 MB gzip a mais, para acelerar 0,1 ms) e **`CompactPredictor` pagou** — entregue na v0.122.0, lendo `.tmc`/`TMC1` em Python de stdlib, medido em Chrome real: `setosa` p=1,00000000 e `0` p=0,99111871 contra o sklearn, 6,3 ms do frio à primeira predição, p95 de 0,2 ms por linha. Achou de quebra que **sete subpacotes que uma app importa pelo nome não iam no artefato Modo A** (`tabular`, `vision`, `query`, `access`, `export`, `presets`, `observability`) — e que presença no zip não é importabilidade: `vision` importa `numpy`/`ort_vision_sdk` no nível do módulo, então roda só com `[wasm] packages` declarado, e o `pwa` é emissor de build, que não entra. Origem: `src/tabular/` | ✅ (v0.120.0 — #178 · v0.122.0 — #191) |

!!! note "O que nunca vem junto"
    Provider, contexto e hook (`useCan`, `usePaginatedQuery`, `useImagePreview`,
    `useTabularPredictor`) ficam de fora por construção: o estado vive no `State`
    da app, e a `view` lê dele. Trazer o ciclo de vida de componente React seria
    importar a solução de um problema que este framework não tem.

## Pós-convergência

| Fase | Escopo | Status |
|---|---|---|
| C | Polimento: `new`/`build --mode`/`run` + hot reload com estado (B primeiro) | ✅ (CLI completo; hot reload preserva-estado ainda é restart) |
| D | Conformância A-vs-B: mesma `view()` → DOM idêntico nos dois modos, no CI | ✅ |
| E | Paridade (reusa extras do `tempest-core`): rotas/URL, listas, overlays, animação CSS, gestos, formulários, mídia, tema/i18n/a11y | ✅ ao vivo (branch `feat/trilho-e-parity`, 7/7 verificados no browser: E.1 rotas URL→view · E.2 listas virtualizadas · E.3 overlays · E.4 animação CSS · E.5 gestos · E.6 forms+media · E.7 a11y/i18n/theme). Follow-ups ✅: view→URL (pushState) + scrollbar proporcional, ambos mesclados e testados (`test_server_navigate.py` · `router.test.js` · `virtualize.test.js`) |

!!! note "Conformância (fase D)"
    Diferente do tempestroid (Qt vs Compose, dois tradutores de `Style`), aqui há
    **um único** tradutor `Style → CSS` no cliente JS. A suite de conformância fixa
    que o **transporte** (WASM vs WebSocket) não altera o resultado: a mesma
    `view()` precisa produzir o mesmo DOM no Modo A e no Modo B.

## Convergência

O mesmo `view()`/state roda nos dois modos sem mudar uma linha. `tempestweb build
--mode wasm|server` escolhe o transporte. O cliente JS (Trilho W) é idêntico nos
três transportes; só a implementação difere (`transport-wasm.js` ·
`transport-ws.js` · `transport-sse.js`), todas atrás da mesma interface do W3.
As capacidades `native/` (Trilho N) têm dois backends por capacidade — mesma API
Python, Modo A chama a Web API direto, Modo B proxia por round-trip. A camada
PWA/offline/WebPush (Trilho P) é compartilhada: o mesmo manifest + service worker
servem os dois modos, com o ramo offline (P2) divergindo só no que cada modo
consegue fazer sem servidor. A camada de produção (Trilho O) é puro Python tipado
sobre o padrão adapter — idêntica nos dois modos. Resultado: o `view()`, o estado,
as capacidades, a observabilidade e a casca PWA são escritos **uma vez** e o
`--mode` só troca o transporte.
