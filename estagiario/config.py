# estagiario/config.py

import os
import sys
from dotenv import load_dotenv

def resource_path_config(relative_path: str) -> str:
    """
    Retorna o caminho absoluto para um recurso.
    Em um bundle PyInstaller, os recursos podem estar em sys._MEIPASS.
    Em desenvolvimento, considera o diretório do script ou um nível acima.
    """
    try:
        # PyInstaller cria uma pasta temporária e armazena o caminho em _MEIPASS
        base_path = sys._MEIPASS
    except Exception:
        # Em desenvolvimento
        # Tenta o diretório do script atual (onde config.py pode estar, ex: estagiario/config.py)
        base_path_script_dir = os.path.abspath(os.path.dirname(__file__))
        # Tenta um nível acima para a raiz do projeto (onde .env geralmente está)
        base_path_project_root = os.path.abspath(os.path.join(base_path_script_dir, ".."))

        # Decide qual base_path usar para o .env
        # Se o .env está na raiz do projeto, usamos base_path_project_root
        # Se o .env está junto com os scripts (menos comum para config.py), usamos base_path_script_dir
        # Para o .env, é mais comum estar na raiz do projeto.
        if os.path.exists(os.path.join(base_path_project_root, ".env")):
             base_path = base_path_project_root
        else:
             base_path = base_path_script_dir # Fallback se .env não está na raiz mas sim junto com o script
    
    # Para outros recursos, pode ser relativo ao diretório do script ou _MEIPASS
    # Ajuste se seus recursos (mapping.xlsx, etc.) tiverem um local fixo diferente.
    # Se 'relative_path' já for um caminho para .env, o base_path acima já o localizou.
    # Se for para outros arquivos, e config.py está em 'estagiario/', então
    # BASEDIR abaixo é mais apropriado para 'pdfs', 'mapping.xlsx'.
    if relative_path == ".env":
        return os.path.join(base_path, relative_path) # Para .env, base_path já está correto

    # Para outros arquivos, vamos usar BASEDIR que é definido mais abaixo
    # e é relativo à raiz do projeto em dev, ou cwd em bundle.
    # Esta função resource_path_config é mais para localizar o .env no início.
    # Para outros caminhos de arquivo, BASEDIR é mais direto.
    # No entanto, para consistência, se for chamado para algo que não é .env:
    if getattr(sys, "frozen", False): # Em bundle
        return os.path.join(sys._MEIPASS, relative_path)
    else: # Em dev, relativo à raiz do projeto
        project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
        return os.path.join(project_root, relative_path)


# Carrega o .env da raiz do projeto ou do diretório do executável/script
# Primeiro tenta o caminho relativo à raiz do projeto (para desenvolvimento)
project_root_env_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".env"))
if os.path.exists(project_root_env_path):
    load_dotenv(project_root_env_path)
else:
    # Tenta o caminho relativo ao diretório do script (para bundle ou se .env estiver junto)
    script_dir_env_path = os.path.abspath(os.path.join(os.path.dirname(__file__), ".env"))
    if os.path.exists(script_dir_env_path):
        load_dotenv(script_dir_env_path)
    else:
        # Se estiver em um bundle PyInstaller e o .env estiver junto ao EXE
        if getattr(sys, "frozen", False):
            bundle_dir_env_path = os.path.abspath(os.path.join(os.path.dirname(sys.executable), ".env"))
            if os.path.exists(bundle_dir_env_path):
                load_dotenv(bundle_dir_env_path)
            else:
                print("AVISO: Arquivo .env não encontrado na pasta do executável.")
        else:
            print(f"AVISO: Arquivo .env não encontrado em '{project_root_env_path}' ou '{script_dir_env_path}'.")


# Leitura da chave da API Gemini
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

if not GEMINI_API_KEY:
    print("ALERTA CRÍTICO: A variável de ambiente GEMINI_API_KEY não foi definida.")
    print("O programa pode não funcionar corretamente sem a chave da API.")
    # Considerar levantar um erro ou instruir o usuário a configurar.
    # raise ValueError("GEMINI_API_KEY não encontrada. Defina-a no arquivo .env ou como variável de ambiente.")


# Base para dados externos (mapping.xlsx, csv de saída, pdfs)
if getattr(sys, "frozen", False) and hasattr(sys, '_MEIPASS'):
    # Em bundle PyInstaller one-file, _MEIPASS é a pasta temporária de extração.
    # Para arquivos de dados que o usuário interage (PDFs, mapping.xlsx),
    # é melhor usar o diretório do executável ou um local configurável.
    # os.getcwd() quando o EXE é clicado geralmente é o diretório do EXE.
    BASEDIR = os.path.dirname(sys.executable) # Diretório do executável
else:
    # Em desenvolvimento, define BASEDIR como a raiz do projeto (um nível acima de 'estagiario')
    BASEDIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

PDF_FOLDER   = os.getenv("PDF_FOLDER",   os.path.join(BASEDIR, "pdfs"))
MAPPING_XLSX = os.getenv("MAPPING_XLSX", os.path.join(BASEDIR, "mapping.xlsx")) # mapping.xlsx na raiz
CSV_OUT      = os.getenv("CSV_OUT",      os.path.join(BASEDIR, "lancamentos_output.csv")) # Saída na raiz

# === Plano de Contas (por empresa) ===
# Diretório onde ficam os planos de contas (um arquivo por empresa, ex.: plans/<EMPRESA>.xlsx)
PLANS_DIR = os.getenv("PLANS_DIR", os.path.join(BASEDIR, "plans"))

# Opcional: um arquivo "default" caso a empresa não tenha um plano específico
# Ex.: DEFAULT_CHART_OF_ACCOUNTS=./plans/default.xlsx
DEFAULT_CHART_OF_ACCOUNTS = os.getenv("DEFAULT_CHART_OF_ACCOUNTS", "")

try:
    os.makedirs(PLANS_DIR, exist_ok=True)
except Exception:
    pass
