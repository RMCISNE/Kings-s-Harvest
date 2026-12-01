#!/bin/bash
# Cria o aplicativo SetePecados.app (Mac). De dois cliques neste arquivo.
cd "$(dirname "$0")"
if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3 nao encontrado. Instale em https://www.python.org/downloads/ e rode este arquivo de novo."
  read -p "Pressione ENTER para fechar..."; exit 1
fi
echo "Instalando as ferramentas (so na primeira vez)..."
python3 -m pip install --user pygame-ce pyinstaller || { echo "Falha ao instalar."; read -p "ENTER..."; exit 1; }
echo "Criando o aplicativo, pode demorar um pouco..."
python3 -m PyInstaller --noconfirm --windowed --name SetePecados sete_pecados.py || { echo "Falha ao criar o app."; read -p "ENTER..."; exit 1; }
echo
echo "Pronto! Seu aplicativo esta em: dist/SetePecados.app"
echo "Arraste o SetePecados.app para a pasta Aplicativos."
echo "Na primeira vez, clique com o botao direito no app > Abrir > Abrir (o Mac avisa porque o app nao e assinado)."
open dist
read -p "Pressione ENTER para fechar..."
