# estagiario/nlp_utils.py
from __future__ import annotations
import os
import json
import re
import pandas as pd

try:
    import google.generativeai as genai
except Exception:  # keep import silent to allow unit tests without the lib
    genai = None

from .config import GEMINI_API_KEY

SYSTEM_INSTRUCTIONS = """
Você é um assistente que LE o texto cru de um extrato bancário/financeiro em português do Brasil.
Sua tarefa é extrair uma lista de lançamentos estruturados em JSON.
REGRAS IMPORTANTES:

1) AGRUPAMENTO DE LINHAS QUEBRADAS
- Muitas instituições quebram a descrição longa em 2+ linhas. Se a linha seguinte NÃO começa com nova data/valor e parece continuação,
  *JUNTE* a descrição com espaços, mantendo a ordem. A saída 'description' deve conter a descrição completa (todas as linhas do lançamento).
- Exemplos de padrões de continuação: indentação igual, ausência de data no início, mesma referência/NSU etc.

2) CAMPOS OBRIGATÓRIOS POR LANÇAMENTO
- "date": string no formato DD/MM/AAAA (ou "", se não existir)
- "description": string descritiva COMPLETA (se for multiline, já concatenada)
- "value": número (negativo para débitos, positivo para créditos). Se impossível inferir, use 0.

3) FORMATAÇÃO DE VALOR
- Converta "1.234,56" para 1234.56 (ponto decimal).
- Débitos geralmente são negativos. Créditos positivos.

4) SAÍDA
- Retorne APENAS um JSON válido, no formato:
  [{"date":"DD/MM/AAAA","description":"...","value":123.45}, ...]

5) NÃO coloque nada além do JSON. Nada de comentários, rótulos, markdown, etc.
"""

def _build_prompt(texto_extrato: str) -> str:
    header = (
        "EXTRATO A SEGUIR (texto OCR/extraído):\n"
        "--------------------------------------\n"
    )
    return header + texto_extrato

def classify_lines(texto_extrato: str) -> str:
    \"\"\"Envia o texto bruto do extrato para o Gemini e retorna a *string JSON* com a lista de lançamentos.
    Não valida aqui; apenas retorna o conteúdo bruto do modelo para ser parseado em parse_classification.\"\"\"
    if genai is None:
        raise RuntimeError("google.generativeai não está instalado no ambiente.")
    if not GEMINI_API_KEY:
        raise RuntimeError("GEMINI_API_KEY não definido.")

    genai.configure(api_key=GEMINI_API_KEY)
    model = genai.GenerativeModel(model_name="gemini-1.5-flash", system_instruction=SYSTEM_INSTRUCTIONS)

    prompt = _build_prompt(texto_extrato)
    resp = model.generate_content(prompt)
    # Em algumas versões, o texto vem em resp.text; em outras, em candidates[0].content.parts
    out = getattr(resp, "text", None)
    if not out:
        try:
            out = resp.candidates[0].content.parts[0].text
        except Exception:
            out = ""
    return out or ""

def parse_classification(raw_json_text: str) -> list[dict]:
    \"\"\"Tenta converter a string do modelo em lista[dict]. Faz saneamento leve e valida colunas básicas.\"\"\"
    if not raw_json_text:
        return []
    # Remove lixo de markdown acidental
    cleaned = raw_json_text.strip()
    cleaned = re.sub(r'^[`\s]*\[', '[', cleaned, flags=re.DOTALL)
    cleaned = re.sub(r'\][`\s]*$', ']', cleaned, flags=re.DOTALL)

    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError:
        # tentativa de correção simples: envolver em [] se veio um único objeto
        cleaned2 = cleaned
        if cleaned2 and cleaned2[0] != '[' and cleaned2[-1] != ']':
            cleaned2 = f"[{cleaned2}]"
        try:
            data = json.loads(cleaned2)
        except Exception:
            return []

    # Normaliza registros
    out = []
    for item in data:
        if not isinstance(item, dict):
            continue
        date = str(item.get("date", "")).strip()
        desc = str(item.get("description", "")).strip()
        val  = item.get("value", 0)
        try:
            val = float(str(val).replace(".", "").replace(",", ".") if isinstance(val, str) else val)
        except Exception:
            val = 0.0
        out.append({"date": date, "description": desc, "value": float(val)})
    return out