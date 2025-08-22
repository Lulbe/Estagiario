# estagiario/match_utils.py
import re
import pandas as pd # MOVIMENTADO PARA O TOPO
from rapidfuzz import process, fuzz

# Regex genérico para datas dd/mm[/aaaa] ou NFdigits no fim
_DATE_SUFFIX = re.compile(r"\s+\d{2}/\d{2}(?:/\d{2,4})?$", flags=re.IGNORECASE)
_NF_SUFFIX = re.compile(r"\s*NF\s*\d+$", flags=re.IGNORECASE)

# A importação de get_embedding e strip_common_patterns foi REMOVIDA daqui,
# pois não são mais usadas após a remoção da lógica de embeddings.
# from .nlp_utils import get_embedding # REMOVIDO
# from .utils import strip_common_patterns # REMOVIDO (ou de onde quer que viesse)


def strip_date_nf(desc: str) -> str:
    """
    Remove um sufixo de data ou NF<number> no fim da string.
    """
    if not isinstance(desc, str): # Adiciona verificação de tipo
        return ""
    s = _DATE_SUFFIX.sub("", desc)
    s = _NF_SUFFIX.sub("", s)
    return s.strip()

def find_all_matches(desc: str, df_mapping: pd.DataFrame, threshold: int = 80, log_callback=print) -> list[tuple[int, float]]:
    """
    Retorna lista de (idx, score) para todos os fuzzy‐matches
    cujo strip_date_nf mapeamento >= threshold.
    Usa a coluna "Descrição" do df_mapping.
    """
    if df_mapping.empty or "Descrição" not in df_mapping.columns:
        # log_callback("DataFrame de mapeamento vazio ou sem coluna 'Descrição' em find_all_matches.")
        return []
    if not isinstance(desc, str) or not desc.strip():
        # log_callback("Descrição de entrada vazia em find_all_matches.")
        return []

    base_desc_cleaned = strip_date_nf(desc)
    
    # Assegura que a coluna "Descrição" é tratada como string e limpa para o matching
    # É importante que o strip_date_nf seja aplicado consistentemente
    choices = df_mapping["Descrição"].astype(str).fillna('').apply(strip_date_nf).tolist()
    
    # `process.extract` retorna uma lista de tuplas: (choice, score, index_in_choices_list)
    # O `index_in_choices_list` corresponde ao índice do DataFrame original `df_mapping`
    # porque `choices` foi gerado diretamente de uma coluna do DataFrame na mesma ordem.
    try:
        results = process.extract(
            base_desc_cleaned,
            choices,
            scorer=fuzz.partial_ratio, # Usar partial_ratio para encontrar substrings parciais com boa pontuação
            limit=None # Obter todos os resultados acima do threshold (filtragem manual abaixo)
        )
    except Exception as e:
        log_callback(f"Erro durante process.extract em find_all_matches: {e}")
        return []

    # Filtra os resultados pelo threshold e mapeia o índice da lista 'choices' de volta para o índice original do DataFrame
    # O 'idx_choice' em 'result' é o índice na lista 'choices'. Como 'choices' foi criado
    # a partir de df_mapping["Descrição"].tolist(), este índice corresponde ao índice do DataFrame.
    # No entanto, é mais seguro usar o índice original do DataFrame se ele for preservado.
    # Se o índice do df_mapping não for um range simples (0, 1, 2...), precisamos garantir o mapeamento correto.
    # `process.extract` retorna o índice da lista `choices`. Se `choices` é `df_mapping["Descrição"].tolist()`,
    # então o índice retornado por `process.extract` é o índice posicional na Series/lista.
    # Para obter o índice original do DataFrame (label do índice), usamos `df_mapping.index[idx_choice]`.
    
    final_matches = []
    for choice_text, score, idx_choice in results:
        if score >= threshold:
            original_df_index = df_mapping.index[idx_choice] # Mapeia para o índice real do DataFrame
            final_matches.append((original_df_index, score))
            
    return final_matches


def substring_matches(desc: str, df_mapping: pd.DataFrame, min_len: int = 20, log_callback=print) -> list[tuple[int, float]]:
    """
    Retorna lista de (idx_df, 100.0) para todos os mapeamentos cuja
    'Descrição' (com strip_date_nf) apareça dentro de 'desc' (também com strip_date_nf)
    e tenha pelo menos min_len caracteres.
    O score é fixado em 100.0 para indicar um match por substring exata.
    """
    if df_mapping.empty or "Descrição" not in df_mapping.columns:
        # log_callback("DataFrame de mapeamento vazio ou sem coluna 'Descrição' em substring_matches.")
        return []
    if not isinstance(desc, str) or not desc.strip():
        # log_callback("Descrição de entrada vazia em substring_matches.")
        return []

    base_desc_cleaned_lower = strip_date_nf(desc).lower()
    
    candidates = []
    for original_idx, row in df_mapping.iterrows(): # Itera sobre as linhas do DataFrame
        mapping_desc = str(row["Descrição"]) # Garante que é string
        mapping_desc_cleaned_lower = strip_date_nf(mapping_desc).lower()
        
        if len(mapping_desc_cleaned_lower) >= min_len and mapping_desc_cleaned_lower in base_desc_cleaned_lower:
            # Adiciona o índice original do DataFrame e um score fixo
            candidates.append((original_idx, 100.0)) 
            
    return candidates

# Importar pandas para a anotação de tipo de df_mapping
# import pandas as pd # REMOVIDO DO FINAL DO ARQUIVO