## 🚀 O que há de novo no CANweaver v2.7.0

Esta versão resolve definitivamente o problema de legibilidade em sistemas operacionais com **tema claro** (Windows e Linux), introduzindo um **sistema completo de temas Claro/Escuro com detecção automática do SO** e alternância instantânea na barra superior, além de refinamentos nos módulos da suíte **GMLAN**.

---

### 🎨 Tema Automático Claro/Escuro (Windows & Linux)
- **Acompanhamento Automático do Tema do Computador (`src/theme.py`):** Ao abrir o CANweaver, o aplicativo detecta automaticamente se o Windows ou Linux está configurado em modo **Claro** ou **Escuro** (usando `QStyleHints.colorScheme()` no Qt 6.5+, com fallbacks nativos para o Registro do Windows, GNOME/GTK `gsettings`, KDE `kdeglobals` e paleta inicial do sistema).
- **Mudança Dinâmica com o SO:** Se o usuário alternar o tema do sistema operacional enquanto o CANweaver estiver aberto, a interface acompanha automaticamente (respeitando caso o usuário tenha invertido o tema manualmente).
- **Botão Compacto para Inverter o Tema:** Novo botão discreto (ícone vetorial de **Sol / Lua**) posicionado logo ao lado do botão **🔌 Conectar** na barra superior, permitindo alternar entre tema claro e escuro com 1 clique e sem reiniciar o programa.
- **Alto Contraste em Toda a Interface:** Paleta (`QPalette`) e folha de estilos global redesenhadas nos modos Claro e Escuro para todas as abas, diálogos e componentes:
  - **Análise (Sniffer):** tabela HEX/BIN/DEC, destaque de bytes alterados, fade de inativos, quadradinhos de bits no modo `BIN`, checkboxes, filtros e bordas de anotações.
  - **Transmissão, Erros CAN & Documentação:** tabela de tarefas cíclicas, linhas de error frames adaptadas para cada tema, editor Markdown e preview renderizado com CSS sincronizado ao vivo.
  - **Widgets / Dashboard & CAN Copilot:** canvas, grade, indicadores, gauges (`Barra Horizontal`, `Barra Vertical`, `Arco`, `Texto`), diálogos de configuração, barra de título nativa no Windows (DWM) e balões de chat do Copilot.

---

### 🚘 Melhorias e Correções na Suíte GMLAN (`custom_widgets/GMLAN/`)
- **Refinamentos de Decodificação (`__gmlan_core.py`):** Aprimoramentos nos decodificadores GMLAN (`0x0C9` status do motor, `0x3E9` velocidade do veículo, `0x1F5` transmissão, `0x4C1` temperaturas, `0x4D1` óleo/combustível, auxiliar OBD-II Mode 1, estimativa de marcha manual e formatação de DIDs GM/UDS).
- **Atualizações nos Painéis GMLAN:** Ajustes e correções no Cockpit Powertrain, Carroceria/Conforto SWCAN, Scanner de Diagnóstico GMW3110, Decodificador de Cabeçalhos e Construtor de Frames 29-bit.

---

### ✅ Qualidade e Testes
- Nova suíte automatizada (`scratch/test_theme_system.py`) cobrindo detecção de tema no Windows/Linux, contraste das paletas Claro/Escuro, alternância em tempo real pelo botão da barra superior e comportamento de override manual.

---

### 📦 Instalação e Execução
```bash
# Clone ou atualize o repositório
git clone https://github.com/gabrielbolzani/CANweaver.git
cd CANweaver

# No Linux / macOS:
chmod +x run.sh
./run.sh

# No Windows:
run.bat
```
