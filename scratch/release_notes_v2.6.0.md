## 🚀 O que há de novo no CANweaver v2.6.0

Esta versão introduz uma **suíte completa de widgets especializados para o protocolo GMLAN** (HS-CAN Global A / PPEI, SWCAN 29-bit e diagnóstico GMW3110), além de melhorias importantes na detecção, configuração e estabilidade de interfaces **SocketCAN** no Linux.

---

### 🚘 Suíte Completa de Widgets GMLAN (`custom_widgets/GMLAN/`)
- **Cockpit Powertrain HS-CAN (`gmlan_powertrain_cockpit.py`):** Telemetria ao vivo de RPM, pedal do acelerador, velocidade do veículo (com fallback SWCAN), ângulo do volante giratório em tempo real, marcha (`P/R/N/D/M`), pressão de freio, torque do motor, velocidade individual das 4 rodas com detecção de patinagem, temperaturas (água, IAT e ambiente), nível de combustível e tensão da bateria.
- **Carroceria, Portas, Luzes & Volante SWCAN (`gmlan_body_comfort.py`):** Monitoramento e controle para barramento GMLAN SWCAN (33.3 kbps), incluindo modo de ignição, portas/porta-malas/capô/travas, iluminação completa, botões do volante, HVAC, odômetro, broadcast de VIN e comandos rápidos (Wake-Up/VNMF e teste de Chime).
- **Scanner de Diagnóstico GMW3110 (`gmlan_diag_scanner.py`):** Descoberta automática de módulos GM (ECM, TCM, BCM, PSCM, EBCM/ABS, Radio, IPC, HVAC, SDM, OnStar), reassemblador **ISO-TP Multi-Frame** completo (`SF`/`FF`/`FC`/`CF`), leitura de DIDs (`0x1A`), leitura e limpeza de DTCs (`0xA9`/`0x04`), console GMW3110 livre, decodificação de NRC (`0x7F`) e simulador de ECU GM.
- **Decodificador de Cabeçalhos & Mapa de ECUs (`gmlan_header_decoder.py`):** Inspetor interativo de cabeçalhos GMLAN 29-bit (`Priority | Arbitration ID | Source ECU`), decodificação ao vivo de frames SWCAN/HS-CAN, mapa automático de topologia de ECUs e guia técnico integrado.
- **Construtor & Injetor de Frames 29-bit (`gmlan_frame_crafter.py`):** Montagem visual de IDs estendidos GMLAN (GMW3104) com pré-visualização binária em tempo real, presets SWCAN e envio único ou cíclico.
- **Núcleo GMLAN Compartilhado (`__gmlan_core.py`):** Biblioteca central de decodificação e banco de dados GMLAN utilizada por toda a suíte.

---

### 🔌 Conexão SocketCAN & Hardware Mais Inteligente (Linux)
- **Detecção de Interfaces CAN no Diálogo de Conexão:** Novo seletor de interfaces com rótulos amigáveis, dicas contextuais, botão **"🔍 Interfaces CAN"** para listar interfaces disponíveis (`can0`, `can1`, `vcan0`) e banner de status ao vivo.
- **Proteção contra conflito `gs_usb` vs `socketcan` no Linux:** Alerta automático quando `gs_usb` é selecionado no Linux (adaptadores candleLight/CANable), oferecendo redirecionamento em 1 clique para `socketcan` sem derrubar outros processos.
- **Reutilização de Interface SocketCAN Ativa:** Quando a interface já está `UP` no mesmo bitrate, o CANweaver conecta diretamente sem derrubar/reiniciar; se estiver em bitrate diferente, solicita confirmação antes de reconfigurar.
- **Fallback automático de `restart-ms`:** Compatibilidade aprimorada em `bring_up_socketcan()` para drivers que não suportam o parâmetro `restart-ms`.

---

### 🛠️ Estabilidade e Correções
- **Desconexão Segura do Barramento CAN (`CANWorker.stop`):** Aguarda o encerramento do loop `recv()` antes de fechar o barramento, evitando erros `EBADF` (Error Code 9) ao desconectar.
- **Limpeza na Descoberta de Widgets Customizados:** Removida a criação automática de pastas desnecessárias ao iniciar ou listar widgets customizados.

---

### 📦 Instalação e Execução:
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
