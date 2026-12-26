# Changelog

Todas as mudanças notáveis do MALUMA KITCHEN ICECREAM. Formato inspirado em
[Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/).

## [1.0.2] - 2026-12-26

### Adicionado
- **Tema oficial Tactical Aerospace / Amber Cockpit** (`ui_qt/theme_tactical_aerospace.qss`):
  paleta escura tática com acento âmbar `#FFB800`, superfícies `#07080A/#0E1015`,
  bordas `#222732` e status verde/vermelho/azul (`#22C55E/#EF4444/#38BDF8`).
- Medidores HUD (`CircularHudGauge`) e matriz visual do `super.img`
  (`SuperMatrixVisualizer`) com paleta dinâmica: no Tactical Aerospace assumem
  automaticamente âmbar/verde/vermelho conforme estado.

### Alterado
- Tema Tactical Aerospace definido como tema padrão da interface (v1.0.2).
- Seletores de tema (Configurações e barra superior) atualizados para o tema Tactical Aerospace.
- Traduções adicionadas para `theme.tactical_aerospace` em `pt_BR`, `en_US` e `es_ES`.
- Banner do projeto atualizado para o estilo Tactical Aerospace (`.github/assets/maluma-kitchen-icecream-banner.svg`).
- Versão do projeto atualizada para `1.0.2`.

### Removido
- Temas antigos removidos da seleção da interface (CRB Slate, Material 3 Expressive, Cyberpunk Neon HUD).

## [Não lançado]

### Adicionado
- **Integração Android root / sem root** (`core/android_bridge.py`): detecta
  Magisk (`/sbin/.magisk/su`, `/data/adb/magisk`) e su AOSP (`/system/xbin`,
  `/system/bin`, `/sbin`) validando `uid=0`, Shizuku (CLI no PATH ou daemon do
  app em `127.0.0.1:9559`) e `adb`. `run_privileged()` escolhe
  `su → shizuku → execução normal`. Configurações ganhou o card **Integração
  Android** com badge **MODO ROOT / MODO SHIZUKU / MODO NÃO-ROOT** e as linhas
  *Fluxo com root* / *Fluxo sem root*; novas chaves traduzidas nas 8 línguas.
- **Release publica o APK Android**: `release.yml` chama
  `build-android-apk.yml` e anexa `*.apk`; novo input `android` (default true)
  para runs manuais, sem bloquear os artefatos desktop se o Android falhar.
- **TWRP Device Tree** (`twrpdtgen`): a aba **Device / Vendor Tree** ganhou a
  opção de gerar árvore TWRP a partir de `recovery.img` (ou `boot.img` em
  dispositivos A/B), com instalação automática via pip, saída normalizada em
  `output/twrp/device/<vendor>/<codename>` e traduções em pt_BR/en_US/es_ES.

### Alterado
- **PySide6>=6.6.0,<6.7.0** fixado nos requisitos (`pyproject.toml`,
  `requirements.txt`): `pip install "PySide6>=6.6.0,<6.7.0"` (instala a
  série 6.6.x, ex.: 6.6.3.1). O workflow Android fixa `PySide6==6.12.1`
  (wheels separadas `cp310-abi3` + NDK r28c, alinhadas com o Python 3.14.2
  do python-for-android).
- **Renomeado para MALUMA KITCHEN ICECREAM v1.0.0** em toda a UI, locales,
  workflows, empacotamento e scripts de instalação (executável
  `MALUMA-KITCHEN-ICECREAM`, pacote `maluma-kitchen-icecream`), com nova
  logo/splash de sorvete e `VERSION = "1.0.0"`.

### Corrigido
- **Geração de `vbmeta.img` travava no app desktop empacotado**: no build
  PyInstaller (Linux/Windows), `sys.executable` é o próprio binário do app, então
  `AvbManager` rodava `MALUMA-KITCHEN-ICECREAM .../avbtool.py make_vbmeta_image`,
  abrindo uma segunda instância do app em vez de executar o script. Agora
  `core.utils.python_executable()` usa o `python3`/`python` do sistema quando o
  app está congelado (mesma estratégia já usada pelo device tree).
- **APK Android fechava sozinho ao abrir (One UI 7/Android 15)**: o workflow
  usava PySide6 6.10.3 (wheels `cp311`, que exigem `libpython3.11.so`), mas o
  `pyside6-android-deploy` puxava python-for-android atualizado que compilava
  Python 3.14.2 (`libpython3.14.so`); o `dlopen` de `QtCore.abi3.so` falhava no
  início. Atualizado para PySide6 6.12.1 (`cp310-abi3`, ligado a
  `libpython3.14.so`), NDK r28c (LOADs alinhados a 16 KB) e adicionada a
  verificação `scripts/verify_android_apk.py` no CI, que falha se a
  `libpython` ou bibliotecas nativas não baterem.
- **Build Android no CI (buildozer)**: o buildozer 1.6.0 listava o preview
  `build-tools;38.0.0-rc2` e, ao normalizar a versão, tentava instalar
  `build-tools;38.0.0rc2` (nome rejeitado pelo `sdkmanager`). O workflow agora
  instala `buildozer==1.6.0` antes do deploy e aplica
  `scripts/patch_buildozer_android.py`: ignora build-tools prerelease e ativa
  `android.skip_update` para manter os SDKs fixados no CI (API 35,
  build-tools 35.0.0, NDK r28c).
- **Build Android APK e release**: `build-android-apk.yml` voltou a construir o
  APK diretamente neste repositório (Qt for Android, nome
  `MalumaKitchenIceCream`, embed de assets/ícone e binários `android_arm64`)
  em vez de delegar a um repositório externo inexistente; `release.yml` voltou
  a chamar o workflow Android e anexar `*.apk`. Badges/links do README
  atualizados para `Maluma_Kitchen_IceCream`.
- **Aba Config (Configurações) espremida/cutada**: a view de Config tinha
  altura natural muito maior que o espaço disponível, o que espremia os cards
  (linhas de ambiente com altura 0) e cortava o conteúdo. Agora o conteúdo da
  aba Config rola (`wrap_scroll`), como já ocorria na aba Workspace.
- Empacotamento `.deb`/TAR/instalador após o rename: `build_deb_qt.sh`
  esperava `dist/Maluma-Kitchen-IceCream` e os scripts referenciavam um ícone inexistente
  (`maluma-kitchen-icecream.png`). Agora usam `dist/MALUMA-KITCHEN-ICECREAM` e o ícone
  real `assets/icons/maluma-kitchen-icecream.png`.
- **APK Android sem logo e sem interface**: o rename apontava para
  `maluma-kitchen-icecream-32.png` (arquivo inexistente) e o buildozer descartava
  `theme.qss`/`locales/*.json`/`keys`/`profiles` (só `py,png,...` entram no
  APK), deixando o app sem estilo e com chaves cruas. Agora
  `scripts/embed_android_assets.py` embute os dados como `.pyc`,
  `core/config.ensure_app_dirs()` os restaura no primeiro run, o ícone do
  launcher vem de `pysidedeploy.spec` (`scripts/make_android_spec.py`) e há
  fallback pintado em `ui_qt/branding.py` caso o PNG falte.
- **Layout de celular**: janelas estreitas (< 720 px) ou Android usam barra de
  navegação inferior, barra superior compacta e logs recolhidos; o desktop
  continua com o rail lateral.

## [26.1] — 2026-12-12

### Adicionado
- **Zoom da interface (80%–200%) e fonte configurável** (`ui_qt/ui_scale.py`):
  escala em tempo real das métricas do QSS ativo (Material e Cyber), fonte
  global do app por família/tamanho base (8–20pt), atalhos `Ctrl++`/`Ctrl+=`,
  `Ctrl+-` e `Ctrl+0`, slider + seletor de fonte em Configurações →
  Aparência e Acessibilidade, indicador rápido `🔍 %` na barra superior e
  persistência via `QSettings`. Gauges da matriz/AVB e alturas de linha das
  tabelas acompanham a escala; HiDPI habilitado via
  `QT_ENABLE_HIGHDPI_SCALING=1`.
- **Tema Cyberpunk Neon HUD** (`ui_qt/theme_cyber_hud.qss`, ciano `#00F0FF` +
  violeta `#A855F7` + esmeralda `#10B981`) como pele alternativa ao Material 3
  Mint, alternável ao vivo em Configurações (persistido via `QSettings`) e
  cobrindo os mesmos seletores da UI atual. Novos widgets
  `ui_qt/cyber_widgets.py`: `CircularHudGauge` (binários no Dashboard, AVB2 na
  aba Boot) e `SuperMatrixVisualizer` (matriz proporcional do `super.img` na
  aba Super, alimentada pelo `lpdump` real via `set_data()`).
- **Gerenciador de Binários** (Configurações → Gerenciar Binários): status
  Instalado/Faltando por ferramenta, download dos faltantes com progresso e
  verificação SHA-256. Manifesto v2 em `binaries/manifest.json` (com
  compatibilidade aos formatos legado e schema v1) cobrindo 7z,
  payload-dumper-go, simg2img/img2simg, lpdump/lpmake/lpunpack/lpadd/lpflash,
  mkfs.erofs/extract.erofs/fsck.erofs, make_ext4fs/mke2fs/e2fsdroid,
  mkfs.f2fs/sload.f2fs, magiskboot, avbtool, zipalign, apksigner, signapk e
  smali/baksmali para Windows/Linux x64/Android ARM64.
  `scripts/fetch_binaries.py` ganhou `--platform`, `--only`, `--force` e
  `--check`; o workflow Android baixa os binários `android_arm64` antes do deploy.
- **AVB2/vbmeta** (`core/avb.py` + card na aba Boot): `info_image`,
  `make_vbmeta_image` com flags de desativação de verificação/hashtree
  (bit 0 + bit 1), `add_hash_footer`/`add_hashtree_footer` para partições
  repacotadas e chaves de teste AOSP `testkey_rsa2048.pem`/`testkey_rsa4096.pem`
  em `assets/keys/`.
- **Perfis de dispositivo** (`core/device_profiles.py` + `assets/profiles/`):
  perfis embutidos (genéricos A-only/A/B/Virtual A/B, Samsung Galaxy Exynos,
  Xiaomi, Motorola), importação de JSON/`lpdump`/`build.prop` e validação
  pré-build do limite do `super.img` na aba Build → Super.
- **Licença GPL-3.0** (`LICENSE` + `license` no `pyproject.toml`).

- Integração Linux **sem `.deb`**: `scripts/install_linux.sh` instala em
  `~/.local` (sem root) e o workflow publica
  `Maluma-Kitchen-IceCream-linux-x64-portable.tar.gz` com o app + instalador, e um
  **executável único** `Maluma-Kitchen-IceCream-linux-x64` (PyInstaller `--onefile`).
- Provisionamento automático de binários por plataforma
  (`scripts/fetch_binaries.py` + `binaries/manifest.json`): lpunpack, lpmake,
  lpdump, magiskboot, payload-dumper-go, zipalign, apksigner e smali/baksmali.
  O `BinaryManager` aceita URLs diretas ou membros de arquivos zip/tar.

- **Debloater real da base One UI**: `core/axml.py` lê o
  `AndroidManifest.xml` (AXML) sem dependências externas, o "Escanear" varre a
  árvore extraída e agrupa por pacote real (categoria, tamanho e caminhos),
  com busca, backup relativo e restauração.
- **Repack EROFS**: detecta o layout do `extract.erofs`
  (`config/<partição>_fs_config`, `_file_contexts`, `_fs_options`) e recupera
  automaticamente o `--mount-point`. Os configs são mesclados com a árvore
  atual, então arquivos adicionados/removidos no port não quebram o
  `mkfs.erofs`.
- `mkfs.erofs` Android (com `--fs-config-file`/`--file-contexts`) é baixado
  pelo manifesto; smali/baksmali 3.0.10 com suporte a **dex 041** (Android 16+).

### Mudado
- Identidade visual unificada como **Maluma-Kitchen-IceCream** (nome do repositório,
  ícones `maluma-kitchen-icecream*.png`, `pyproject.toml`, scripts `.deb`, instalador
  portátil e workflows). Artefatos padronizados como `Maluma-Kitchen-IceCream-*` e
  `--add-data plugins` incluído nos builds Windows/Linux.

### Corrigido
- **“24 binários faltando” ao abrir o app**: as ferramentas sem URL no Linux
  (`fsck.erofs`, `signapk`) agora têm fonte — `fsck.erofs` estático do
  erofs-utils (v1.8.10 genérico; a v1.9.x exige AVX2) e o shim `signapk`
  também instalado pelo diálogo Gerenciar Binários. O `BinaryManager` passou
  a procurar também em `/usr/sbin`/`/sbin` (PATH de sessão gráfica costuma
  excluí-los) e a criar symlinks em `binaries/linux_x64/` para ferramentas
  já instaladas via pacotes do sistema. `sha256` vazio/`null` é tratado
  como opcional e não bloqueia o download (entradas do build-tools seguem
  sem hash fixado).
- URLs mortas do manifesto antigo: `signapk.jar` (repositório removido; no
  Windows o fluxo principal é o `apksigner.jar`) e `baksmali` 3.0.12
  (passa a usar o jar do Google Maven).
- Repack EXT4/F2FS agora resolve `make_ext4fs`/`mke2fs`/`mkfs.f2fs`/
  `sload.f2fs` pelo `BinaryManager` (binários baixados ou PATH), não apenas
  via `shutil.which`.
- **Patch de assinatura do `services.jar`**: agora edita o dex direto e
  entende o container dex 041 do Android 16. O baksmali só lia a primeira
  entrada do container e o smali 3.0.10 não regravava o container, então o
  patch podia reportar sucesso sem alterar os métodos reais. O patcher corrige
  `compareSignatures(...)I`, `compareSignatureArrays`, `comparePackageSignatures`
  e `verifySignatures`, reescreve o JAR no lugar (backup `.bak`) e informa a
  quantidade real de métodos alterados. Os `services.odex`/`.vdex`/`.art`
  antigos ao lado do JAR são renomeados para `.bak`, senão a ART continuaria
  carregando o código compilado sem o patch.
- O `.deb`/ZIP agora empacotam `locales/`, `assets/` e `binaries/` (antes a
  interface instalada aparecia com chaves cruas e sem ferramentas).
- `.deb` Linux do CI exigia `GLIBC_2.38` (build no Ubuntu 24.04) e não abria em
  sistemas com glibc mais antiga (ex.: Linux Mint 21.3, glibc 2.35). O job Linux
  agora compila em `ubuntu-22.04`.

## [v0.1.9] — 2026-12-08

### Mudado
- **UI migrada de Flet para PySide6 (Qt)** no desktop. `main.py` agora inicia
  `ui_qt.app`; a interface Flet anterior permanece em `ui/` como referência
  (`main_flet.py`).
- Nova UI Qt em `ui_qt/` com tema **Material 3 Expressive** alinhado ao MIO
  Kitchen: paleta verde-menta (`#52DFB0`), superfícies tonais
  (`#0F1512`/`#171D19`/`#262B27`), cantos expressivos e fontes Google Sans/Roboto.
- Navegação lateral com grupos: **Início · Projeto · Modificar · Construir ·
  Scripts · Configurações** (estilo MIO Kitchen), com sub-abas por grupo.
- Header compacto: seletor de projeto, `+ Novo Projeto`, idioma em menu,
  badge de logs e toggle do inspector.
- Console de logs recolhível com filtro ALL/INFO/WARN/ERROR, auto-scroll,
  limpar e exportar.
- `requirements.txt`/`pyproject.toml`: dependência principal passa a ser
  `PySide6`; script de entrada `maluma-kitchen-icecream = "ui_qt.app:main"`.

### Adicionado
- Empacotamento Qt: `scripts/build_deb_qt.sh` gera um `.deb` a partir da saída
  do PyInstaller (`dist/MalumaKitchenIceCream`), com desktop entry e ícones.
- Workflows Windows/Linux atualizados para **PyInstaller** (sem Flutter/Flet).
- `CHANGELOG.md`.

### Corrigido
- **Tela cinza/em branco:** o `section_header(... expand=True)` dentro da coluna
  rolável do dashboard gerava um layout de 100.000 px e cobria a área de
  conteúdo com um bloco sólido. O `expand` vertical indevido foi removido.
- Barra de progresso do dashboard espremida (agora com `expand` no eixo certo).
- `.deb` instalado em `/opt` sem permissão de escrita: o app agora usa
  `~/.local/share/MalumaKitchenIceCream` para `projects/`, `binaries/` e `plugins/`.
- Detecção de EROFS com magic number em ordem de bytes invertida e extração via
  `fsck.erofs` quando `extract.erofs` não está disponível.
- Diálogo de novo projeto: `NameError: dialog is not defined` nos callbacks
  Criar/Cancelar.

### Removido / Legado
- Android (`.apk`) passa a ser legado: o workflow Android foi mantido apenas
  para execução manual e a Release é desktop-only (Windows + Linux `.deb`).
- `NavigationRail` do Flet foi abandonado (quebrava no Flet 1.1.4 desktop);
  a barra lateral Qt substitui a navegação por abas.

## [v0.1.8]

### Mudado
- Tema HUD/Cyber Dark no Flet, navegação horizontal em abas, console de logs
  responsivo (painel no desktop e gaveta modal no mobile).

## [v0.1.7]

### Adicionado
- Botão **+ Novo Projeto** sempre visível no header e **Project Inspector**
  lateral (criar/excluir projeto, switches de extração, selecionar/extrair ROM).
- Dashboard estilo *workspace summary* do CRB: cards de resumo, Device e Kernel.

## [v0.1.6]

### Mudado
- Reestruturação modular da UI Flet: `ui/theme.py`, `ui/state.py`,
  `ui/components/` e `ui/views/` (dashboard, extrator, partições, boot, tweaks,
  patching, build, configurações).

## [v0.1.5]

### Corrigido
- Permissão de escrita em instalação de sistema (`/opt`): dados do usuário
  passam para `~/.local/share/MalumaKitchenIceCream`.

## [v0.1.4]

### Adicionado
- Pacote `.deb` *source* (`Architecture: all`) para compatibilidade com CPUs
  antigas, além do pacote gerado pelo Flet.

## [v0.1.3] e [v0.1.2]

### Corrigido
- Builds do GitHub Actions: `flet build --yes` (sem prompt interativo) e setup
  do Android SDK sem o pacote obsoleto `tools`.

## [v0.1.1]

### Adicionado
- Módulos avançados: Samsung CSC/OMC, patching/assinatura (APK/ZIP,
  `services.jar`), gerenciador de `super.img` e ponte Android
  (root/Shizuku/armazenamento).
- Workflows endurecidos (permissões de release, artefatos tolerantes a falha).

## [v0.1.0]

### Adicionado
- Estrutura inicial do projeto: motor em Python, UI Flet, binários por
  plataforma, CI/CD para Windows/Linux/Android e Release por tag.
