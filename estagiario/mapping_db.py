# estagiario/mapping_db.py
import os
import pandas as pd
from .config import MAPPING_XLSX # Apenas MAPPING_XLSX é necessário de config.py

# Todas as importações relacionadas a embeddings foram removidas:
# import hashlib
# import pickle
# from .config import EMBEDDINGS_CACHE_FOLDER # REMOVIDO
# from .nlp_utils import get_embedding # REMOVIDO
# from .match_utils import strip_common_patterns # REMOVIDO

def load_mapping_db(sheet_name: str, log_callback=print) -> pd.DataFrame: # Adicionado log_callback
    """
    Carrega a aba `sheet_name` de `mapping.xlsx`. Se não existir o arquivo ou a aba,
    retorna um DataFrame vazio com colunas padrão.
    """
    expected_cols = ["Descrição", "Histórico", "Débito", "Crédito"]
    empty_df = pd.DataFrame(columns=expected_cols)

    if not os.path.exists(MAPPING_XLSX):
        log_callback(f"ℹ️ Arquivo de mapeamento {MAPPING_XLSX} não encontrado. Usando DataFrame vazio.")
        return empty_df

    try:
        # Ler todas as colunas como string para evitar problemas de tipo e depois converter se necessário
        all_sheets = pd.read_excel(MAPPING_XLSX, sheet_name=None, dtype=str, engine='openpyxl')
        
        if sheet_name in all_sheets:
            df = all_sheets[sheet_name]
            # Garantir que todas as colunas esperadas existam, preencher com '' se não
            for col in expected_cols:
                if col not in df.columns:
                    df[col] = '' # Adiciona a coluna com strings vazias
            # Retornar apenas colunas esperadas e preencher NaNs com strings vazias
            return df[expected_cols].fillna('')
        else:
            log_callback(f"ℹ️ Aba '{sheet_name}' não encontrada em {MAPPING_XLSX}. Usando DataFrame vazio.")
            return empty_df
            
    except Exception as e:
        log_callback(f"⚠️ Erro ao ler {MAPPING_XLSX}: {e}. Retornando DataFrame vazio.")
        return empty_df


def save_mapping_db(df: pd.DataFrame, sheet_name: str, log_callback=print) -> None: # Adicionado log_callback
    """
    Salva `df` na aba `sheet_name` de `mapping.xlsx`, preservando as demais abas.
    Se o arquivo não existir, ele será criado.
    """
    all_sheets = {} # Dicionário para armazenar todas as abas

    if os.path.exists(MAPPING_XLSX):
        try:
            # Tenta ler as abas existentes se o arquivo já existe, lendo tudo como string
            all_sheets = pd.read_excel(MAPPING_XLSX, sheet_name=None, dtype=str, engine='openpyxl')
            # Preencher NaNs que podem ter sido lidos ao carregar as outras abas
            for s_name, s_df in all_sheets.items():
                if isinstance(s_df, pd.DataFrame): # Segurança
                    all_sheets[s_name] = s_df.fillna('')
                else: # Se alguma "aba" não for um DataFrame, remove para evitar erro ao salvar
                    log_callback(f"Aviso: Aba '{s_name}' em {MAPPING_XLSX} não é um DataFrame válido e será ignorada/removida ao salvar.")
                    del all_sheets[s_name]

        except FileNotFoundError: # Embora já verificado com os.path.exists, por segurança
            log_callback(f"ℹ️ Arquivo {MAPPING_XLSX} não encontrado ao tentar ler para salvar. Será criado um novo.")
            all_sheets = {}
        except Exception as e:
            log_callback(f"⚠️ Erro ao ler {MAPPING_XLSX} para salvar (preservando abas): {e}. Tentando criar/sobrescrever com a aba atual.")
            all_sheets = {} # Inicia vazio para garantir que a escrita prossiga apenas com a aba atual

    # Prepara o DataFrame da aba atual para ser salvo
    expected_cols = ["Descrição", "Histórico", "Débito", "Crédito"]
    df_to_save = df.copy() # Trabalha com uma cópia

    for col in expected_cols:
        if col not in df_to_save.columns:
            df_to_save[col] = '' # Adiciona coluna se não existir
    
    # Manter apenas as colunas esperadas, na ordem correta, e converter tudo para string para consistência no Excel
    # Preenche NaNs com string vazia ANTES de converter para string, para evitar 'nan' literal.
    df_to_save = df_to_save[expected_cols].fillna('').astype(str)

    # Opcional: Remover duplicatas baseadas em 'Descrição' E 'Histórico', mantendo a última ocorrência.
    # Isso ajuda a manter a base de mapeamento limpa.
    # Se você precisar de múltiplas regras para a mesma "Descrição" mas com "Histórico" diferentes,
    # esta lógica de drop_duplicates está correta.
    # Se a chave de unicidade for apenas "Descrição", ajuste o subset.
    if not df_to_save.empty:
        df_to_save.drop_duplicates(subset=['Descrição', 'Histórico'], keep='last', inplace=True)

    # Atualiza ou adiciona a aba específica com o novo DataFrame (já processado)
    all_sheets[sheet_name] = df_to_save

    try:
        # Escreve todas as abas (antigas preservadas + nova/atualizada) de volta ao arquivo
        with pd.ExcelWriter(MAPPING_XLSX, engine='openpyxl') as writer: # mode='w' é implícito e sobrescreve
            for name, sheet_df_write_final in all_sheets.items():
                if not isinstance(sheet_df_write_final, pd.DataFrame):
                    log_callback(f"Aviso: Pulando aba '{name}' ao salvar, pois não é um DataFrame após o processamento.")
                    continue
                
                # Certifica-se de que apenas as colunas esperadas estão no DataFrame final da aba
                # e que estão como string e NaNs preenchidos.
                final_cols_for_sheet = [c for c in expected_cols if c in sheet_df_write_final.columns]
                sheet_df_write_final[final_cols_for_sheet].fillna('').astype(str).to_excel(writer, sheet_name=name, index=False)
        log_callback(f"✅ Mapeamento salvo com sucesso em {MAPPING_XLSX} (aba: '{sheet_name}').")
    except Exception as e:
        log_callback(f"❌ Erro Crítico ao salvar o arquivo de mapeamento '{MAPPING_XLSX}': {e}")
        log_callback("   Verifique as permissões de escrita, se o arquivo está aberto por outro programa, ou o caminho.")
        # Em uma aplicação GUI, seria bom notificar o usuário sobre essa falha.

# Todas as funções relacionadas a embeddings como get_file_hash, load_or_generate_plan_embeddings
# foram REMOVIDAS deste arquivo, pois essa lógica não é mais usada.
