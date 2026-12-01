#!/bin/bash
# Mac/Linux: jogar direto, sem criar o app. De dois cliques neste arquivo.
cd "$(dirname "$0")"
python3 -c "import pygame" 2>/dev/null || python3 -m pip install --user pygame-ce
python3 sete_pecados.py
