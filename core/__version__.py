"""Fonte única de versão do Maluma Kitchen IceCream.

O ``pyproject.toml`` mantém o mesmo número para empacotamento;
``tests/test_version_parity.py`` falha se os dois divergirem.
"""

__version__ = "1.0.2"
DISPLAY_VERSION = f"V{__version__}"
