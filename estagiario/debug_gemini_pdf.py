# debug_gemini_pdf.py
import os
import sys
import json
import requests
from dotenv import load_dotenv

# Desativa avisos de SSL inseguro apenas quando explicitamente desativado para o teste
from requests.packages.urllib3.exceptions import InsecureRequestWarning

def run_debug_test(pdf_path: str, api_key: str, disable_ssl_verify: bool):
    """
    Executa um teste de baixo nível para a API Gemini, com opção para desativar a verificação SSL.
    """
    print("--- INICIANDO TESTE DE DEPURAÇÃO DA API GEMINI (COM OPÇÃO SSL) ---")

    # 1. Validação do arquivo PDF
    if not os.path.exists(pdf_path):
        print(f"\nERRO: Arquivo PDF não encontrado: '{pdf_path}'")
        return
    print(f"\n[PASSO 1/3] Arquivo PDF encontrado: '{pdf_path}'")

    # 2. Leitura e preparação dos dados
    try:
        with open(pdf_path, "rb") as f:
            pdf_bytes = f.read()
        
        model = "gemini-1.5-pro-latest"
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
        headers = {"Content-Type": "application/json"}
        prompt = "Extraia todo o conteúdo textual deste documento PDF. Retorne apenas o texto bruto."
        payload = {
            "contents": [{"parts": [{"text": prompt}, {"inline_data": {"mime_type": "application/pdf", "data": __import__("base64").b64encode(pdf_bytes).decode("utf-8")}}] }],
            "safetySettings": [{"category": c, "threshold": "BLOCK_NONE"} for c in ["HARM_CATEGORY_HARASSMENT", "HARM_CATEGORY_HATE_SPEECH", "HARM_CATEGORY_SEXUALLY_EXPLICIT", "HARM_CATEGORY_DANGEROUS_CONTENT"]]
        }
        print(f"[PASSO 2/3] Requisição preparada para o endpoint: {url.split('?')[0]}")
    except Exception as e:
        print(f"\nERRO ao preparar a requisição: {e}")
        return

    # 3. Envio da Requisição
    ssl_verification_status = not disable_ssl_verify
    
    if disable_ssl_verify:
        requests.packages.urllib3.disable_warnings(InsecureRequestWarning)
        print("\nAVISO DE SEGURANÇA: Verificação de certificado SSL foi DESATIVADA para este teste.")
    
    print(f"[PASSO 3/3] Enviando requisição (Verificação SSL: {ssl_verification_status})...")
    
    try:
        # O parâmetro 'verify' controla a verificação do certificado SSL
        response = requests.post(url, headers=headers, json=payload, verify=ssl_verification_status, timeout=180)

        print("\n--- ANÁLISE DA RESPOSTA DA API ---")
        print(f"Status Code da Resposta: {response.status_code}")
        
        try:
            response_json = response.json()
            print("\nConteúdo da Resposta (JSON Formatado):")
            print(json.dumps(response_json, indent=2, ensure_ascii=False))

            if 'error' in response_json:
                print("\n❌ ERRO EXPLÍCITO RETORNADO PELA API:")
                error_details = response_json['error']
                print(f"   Código: {error_details.get('code')}, Status: {error_details.get('status')}")
                print(f"   Mensagem: {error_details.get('message')}")
            elif 'candidates' in response_json and response_json['candidates']:
                print("\n--- RESULTADO DA EXTRAÇÃO ---")
                print("✅ SUCESSO! A API respondeu com conteúdo.")
            else:
                print("⚠️ AVISO: A resposta JSON não contém 'candidates' nem 'error'.")

        except json.JSONDecodeError:
            print("\nConteúdo da Resposta (Não é JSON Válido):")
            print(response.text)

    except requests.exceptions.SSLError as e:
        print(f"\n❌ ERRO CRÍTICO DE SSL: A verificação do certificado falhou.")
        print("   CAUSA MAIS PROVÁVEL: A sua rede (corporativa) usa um certificado personalizado (man-in-the-middle).")
        print("   SOLUÇÃO: Tente executar o script novamente e escolha 's' para desativar a verificação SSL para confirmar.")
        print("   A solução permanente é obter o certificado raiz da sua empresa e configurar o Python para usá-lo.")
        print(f"   Detalhes do erro: {e}")
    except requests.exceptions.RequestException as e:
        print(f"\nERRO CRÍTICO DE CONEXÃO: Falha ao comunicar com a API do Google.")
        print(f"   Detalhes do erro: {e}")

    print("\n--- TESTE DE DEPURAÇÃO CONCLUÍDO ---")


if __name__ == "__main__":
    load_dotenv()
    api_key_from_env = os.getenv("GEMINI_API_KEY")

    if not api_key_from_env:
        print("ERRO: 'GEMINI_API_KEY' não encontrada no arquivo .env.")
    else:
        pdf_file_path = input("Por favor, cole o caminho completo do seu arquivo PDF e pressione Enter: ").strip().strip('"\'')
        
        disable_ssl_input = input("Tentar desativar a verificação de segurança SSL? (Isto é inseguro, mas útil para depurar redes corporativas) [s/N]: ").lower().strip()
        disable_ssl = (disable_ssl_input == 's')
        
        run_debug_test(pdf_file_path, api_key_from_env, disable_ssl)

