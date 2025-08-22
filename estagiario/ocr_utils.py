# estagiario/ocr_utils.py

import os
import json
import requests # Usaremos requests diretamente para maior controlo
import base64
from .config import GEMINI_API_KEY

# Desativa avisos de SSL inseguro. Necessário se a verificação for desativada.
from requests.packages.urllib3.exceptions import InsecureRequestWarning
requests.packages.urllib3.disable_warnings(InsecureRequestWarning)


def extract_text_from_pdf_with_requests(pdf_path: str, log_callback=print) -> str:
    """
    Envia o arquivo PDF para a API Gemini usando a biblioteca 'requests'.
    Esta abordagem oferece mais controlo sobre a ligação, incluindo a verificação SSL.
    """
    if not GEMINI_API_KEY:
        log_callback("❌ ERRO CRÍTICO em ocr_utils: GEMINI_API_KEY não está configurada.")
        return ""
    if not os.path.exists(pdf_path):
        log_callback(f"❌ ERRO em ocr_utils: Arquivo PDF não encontrado em '{pdf_path}'")
        return ""

    file_name = os.path.basename(pdf_path)
    log_callback(f"⚙️ Processando PDF '{file_name}' com a API Gemini (usando o método 'requests')...")
    
    # URL do endpoint da API
    model = "gemini-1.5-pro-latest" # Usando o modelo mais capaz para garantir
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={GEMINI_API_KEY}"
    
    # Headers da requisição
    headers = {"Content-Type": "application/json"}
    
    # Prompt para a extração
    prompt = (
        "Extraia todo o conteúdo textual deste documento PDF, página por página, na ordem em que aparecem. "
        "Se algumas páginas ou seções do PDF forem imagens (como documentos escaneados), "
        "realize o Reconhecimento Óptico de Caracteres (OCR) para extrair o texto dessas imagens. "
        "Combine todo o texto extraído em uma única string de texto."
    )
    
    try:
        # Ler o arquivo e codificar em base64 para o payload JSON
        with open(pdf_path, "rb") as f:
            pdf_bytes = f.read()
        pdf_base64 = base64.b64encode(pdf_bytes).decode("utf-8")
        
        # Corpo da requisição (payload)
        payload = {
            "contents": [{
                "parts": [
                    {"text": prompt},
                    {"inline_data": {"mime_type": "application/pdf", "data": pdf_base64}}
                ]
            }],
            "safetySettings": [
                {"category": "HARM_CATEGORY_HARASSMENT", "threshold": "BLOCK_NONE"},
                {"category": "HARM_CATEGORY_HATE_SPEECH", "threshold": "BLOCK_NONE"},
                {"category": "HARM_CATEGORY_SEXUALLY_EXPLICIT", "threshold": "BLOCK_NONE"},
                {"category": "HARM_CATEGORY_DANGEROUS_CONTENT", "threshold": "BLOCK_NONE"}
            ]
        }
        
        log_callback(f"  ↪️ Enviando requisição para o endpoint do Gemini...")
        
        # AQUI ESTÁ A CORREÇÃO PRINCIPAL: verify=False
        # Isto instrui a biblioteca 'requests' a não verificar o certificado SSL,
        # contornando o problema da firewall da sua empresa.
        response = requests.post(url, headers=headers, json=payload, verify=False, timeout=180)
        
        log_callback(f"  ✅ Resposta recebida da API com Status Code: {response.status_code}")

        # Analisar a resposta
        if response.status_code == 200:
            response_json = response.json()
            
            # Tentar extrair o texto da resposta
            try:
                text = response_json['candidates'][0]['content']['parts'][0]['text']
                log_callback(f"  ✅ Texto extraído com sucesso de '{file_name}'.")
                return text
            except (KeyError, IndexError, TypeError) as e:
                log_callback(f"  ⚠️ A resposta da API foi bem-sucedida, mas a estrutura do JSON é inesperada ou não contém texto.")
                log_callback(f"     Detalhes do erro de parsing: {e}")
                log_callback(f"     Resposta JSON recebida: {response_json}")
                return ""
        else:
            log_callback(f"  ❌ ERRO: A API retornou um status diferente de 200.")
            log_callback(f"     Conteúdo da resposta de erro: {response.text}")
            return ""

    except requests.exceptions.RequestException as e:
        log_callback(f"❌ ERRO CRÍTICO DE CONEXÃO em ocr_utils: Falha ao comunicar com a API do Google.")
        log_callback(f"   Este erro pode ser causado por problemas de rede, firewall, ou DNS.")
        log_callback(f"   Detalhes do erro: {e}")
        return ""
    except Exception as e:
        import traceback
        log_callback(f"❌ ERRO INESPERADO em ocr_utils: {e}")
        log_callback(traceback.format_exc())
        return ""

