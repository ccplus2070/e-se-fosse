#!/usr/bin/env bash
# Prepara o notebook (Ubuntu 24.04) para rodar o Estúdio E Se Fosse em Docker.
#
# Do Windows, depois de instalar o Ubuntu com o OpenSSH marcado:
#   scp servidor\preparar-notebook.sh USUARIO@IP:
#   ssh -t USUARIO@IP "bash preparar-notebook.sh"
#
# Instala: git, ssh, Docker (repositório oficial) e, se houver placa NVIDIA,
# o driver e o nvidia-container-toolkit. Ajusta o notebook para não dormir
# com a tampa fechada. Pode rodar de novo sem problema.
set -euo pipefail

echo "==> Pacotes básicos"
sudo apt-get update
sudo apt-get install -y ca-certificates curl gnupg git openssh-server pciutils
sudo systemctl enable --now ssh

echo "==> Docker (repositório oficial)"
if ! command -v docker >/dev/null; then
  sudo install -m 0755 -d /etc/apt/keyrings
  sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
  sudo chmod a+r /etc/apt/keyrings/docker.asc
  codinome=$(. /etc/os-release && echo "${UBUNTU_CODENAME:-$VERSION_CODENAME}")
  echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu ${codinome} stable" \
    | sudo tee /etc/apt/sources.list.d/docker.list >/dev/null
  sudo apt-get update
  sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
fi
sudo systemctl enable --now docker
sudo usermod -aG docker "$USER"

echo "==> Placa de vídeo"
if lspci | grep -qi nvidia; then
  echo "NVIDIA encontrada: instalando driver e nvidia-container-toolkit"
  sudo apt-get install -y ubuntu-drivers-common
  sudo ubuntu-drivers install
  curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey \
    | sudo gpg --dearmor --yes -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg
  curl -fsSL https://nvidia.github.io/libnvidia-container/stable/deb/nvidia-container-toolkit.list \
    | sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#g' \
    | sudo tee /etc/apt/sources.list.d/nvidia-container-toolkit.list >/dev/null
  sudo apt-get update
  sudo apt-get install -y nvidia-container-toolkit
  sudo nvidia-ctk runtime configure --runtime=docker
  sudo systemctl restart docker
  GPU="sim"
else
  echo "Sem placa NVIDIA: o desenho vai pelo Gemini (pago), dentro do limite diário."
  GPU="nao"
fi

echo "==> Tampa fechada não suspende (o notebook vira servidor)"
for chave in HandleLidSwitch HandleLidSwitchExternalPower HandleLidSwitchDocked; do
  if grep -qE "^#?${chave}=" /etc/systemd/logind.conf; then
    sudo sed -i -E "s/^#?${chave}=.*/${chave}=ignore/" /etc/systemd/logind.conf
  else
    echo "${chave}=ignore" | sudo tee -a /etc/systemd/logind.conf >/dev/null
  fi
done
sudo systemctl mask sleep.target suspend.target hibernate.target hybrid-sleep.target >/dev/null

echo
echo "================================================================"
echo " Pronto. Reinicie para valer o driver e o grupo docker:"
echo "   sudo reboot"
echo
echo " Usuário: $USER"
echo " IP:      $(hostname -I | awk '{print $1}')"
echo " NVIDIA:  $GPU"
echo
echo " No Windows, coloque em implantar.config:"
echo "   \"servidor\": \"$USER@$(hostname -I | awk '{print $1}')\""
echo "   \"gpu\": $([ "$GPU" = sim ] && echo true || echo false)"
echo "================================================================"
