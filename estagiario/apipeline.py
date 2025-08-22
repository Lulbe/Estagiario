# estagiario/pipeline.py

import os
import json
import pandas as pd
from .config import MAPPING_XLSX, GEMINI_API_KEY, PDF_FOLDER
from .pdf_utils import extract_text_from_pdf
from .nlp_utils import classify_lines, parse_classification
from .mapping_db import load_mapping_db, save_mapping_db
from .match_utils import find_all_matches, substring_matches


def process_excel(path: str) -> list[dict]:
    log_callback = getattr(process_excel, 'log_callback', print)
    ext = os.path.splitext(path)[1].lower()
    engine = "xlrd" if ext == ".xls" else "openpyxl"
    try:
        df = pd.read_excel(path, engine=engine)
    except Exception as e:
        log_callback(f"  ❌ Erro ao ler arquivo Excel '{os.path.basename(path)}' com engine '{engine}': {e}")
        return []
    col_map = {}
    potential_cols = {"Data": ["data", "date"], "Descrição": ["descrição", "description", "histórico", "descri"], "Valor": ["valor", "value", "montante", "crédito", "débito"]}
    df_cols_lower = {col.lower().strip(): col for col in df.columns}
    for target_col, alt_names in potential_cols.items():
        for alt_name in alt_names:
            found_col_original_case = None
            for df_col_lower, original_case_col in df_cols_lower.items():
                if alt_name == "descri" and df_col_lower.startswith(alt_name):
                    found_col_original_case = original_case_col
                    break
                elif df_col_lower == alt_name:
                    found_col_original_case = original_case_col
                    break
            if found_col_original_case:
                col_map[found_col_original_case] = target_col
                break
    df = df.rename(columns=col_map)
    missing_std_cols = [c for c in ("Data","Descrição","Valor") if c not in df.columns]
    if missing_std_cols:
        log_callback(f"  ⚠️ No arquivo '{os.path.basename(path)}', colunas padrão não encontradas diretamente: {missing_std_cols}. Colunas encontradas: {list(df.columns)}")
        if "Descrição" not in df.columns or "Valor" not in df.columns:
             log_callback(f"  ❌ Colunas essenciais 'Descrição' ou 'Valor' não mapeadas. Pulando arquivo.")
             return []
    if "Data" in df.columns:
        try:
            df["Data"] = pd.to_datetime(df["Data"], dayfirst=True, errors='coerce').dt.strftime("%d/%m/%Y")
            df["Data"].fillna("Data Inválida", inplace=True)
        except Exception as e:
            log_callback(f"  ⚠️ Aviso: Não foi possível converter consistentemente a coluna 'Data' para DD-MM-YYYY em '{os.path.basename(path)}'. Erro: {e}. Mantendo como string.")
            df["Data"] = df["Data"].astype(str)
    else:
        log_callback(f"  ⚠️ Coluna 'Data' não encontrada em '{os.path.basename(path)}'. Lançamentos ficarão sem data.")
        df["Data"] = "Data N/A"
    if "Valor" in df.columns:
        df["Valor_Original_Str"] = df["Valor"].astype(str)
        df["Valor"] = df["Valor"].astype(str).str.replace(r'[^\d.,\-]', '', regex=True)
        def clean_value(v_str):
            if isinstance(v_str, (int, float)): return float(v_str)
            if not isinstance(v_str, str): return 0.0
            has_comma = ',' in v_str; has_dot = '.' in v_str
            if has_comma and has_dot:
                if v_str.rfind('.') < v_str.rfind(','):
                    v_str = v_str.replace('.', ''); v_str = v_str.replace(',', '.')
            elif has_comma: v_str = v_str.replace(',', '.')
            try: return float(v_str)
            except ValueError: return 0.0
        df["Valor"] = df["Valor"].apply(clean_value)
        df["Valor"] = pd.to_numeric(df["Valor"], errors='coerce').fillna(0.0)
    else:
        log_callback(f"  ⚠️ Coluna 'Valor' não encontrada em '{os.path.basename(path)}'. Lançamentos ficarão com valor 0.")
        df["Valor"] = 0.0; df["Valor_Original_Str"] = "Valor N/A"
    if "Descrição" not in df.columns: df["Descrição"] = ""
    df_final = df.rename(columns={"Data":"date","Descrição":"description","Valor":"value"})
    cols_to_return = []
    for col_std_name, col_api_name in {"Data":"date","Descrição":"description","Valor":"value"}.items():
        if col_std_name in df.columns or col_api_name in df_final.columns :
            cols_to_return.append(col_api_name)
        else:
            df_final[col_api_name] = "" if col_api_name != "value" else 0.0
            cols_to_return.append(col_api_name)
    return df_final[cols_to_return].to_dict(orient="records")

def process_pdfs(empresa: str, input_dir: str, output_csv: str, force: bool = False, log_callback=print, missing_cb=None, choose_cb=None, manual_entries: list[dict] = None, skip_file_processing: bool = False, selected_files: list[str] = None):
    process_excel.log_callback = log_callback
    if not GEMINI_API_KEY:
        log_callback("ERRO CRÍTICO: A chave da API Gemini (GEMINI_API_KEY) não está configurada em config.py.")
        log_callback("O processamento não pode continuar. Verifique o arquivo .env ou as variáveis de ambiente.")
        return
    log_callback(f"--- Iniciando Pipeline para Empresa: {empresa} ---")
    log_callback(f"🔄 Carregando mapeamento de '{MAPPING_XLSX}' para: {empresa}")
    mapping_df = load_mapping_db(empresa, log_callback=log_callback)
    if mapping_df.empty:
        log_callback(f"⚠️  Atenção: Nenhum mapeamento encontrado para a empresa '{empresa}'. Todos os lançamentos serão 'NÃO MAPEADO' ou pedirão novos mapeamentos.")
    lancamentos = []
    if manual_entries:
        log_callback(f"✍️  Injetando {len(manual_entries)} lançamentos manuais...")
        for entry in manual_entries:
            hist, date_str, value_num = entry["histórico"], entry["date"], entry["value"]
            match_manual = mapping_df[mapping_df['Histórico'].astype(str).str.strip().str.lower() == str(hist).strip().lower()]
            deb, cred = ("", "")
            if not match_manual.empty:
                deb = match_manual.iloc[0].get("Débito", "")
                cred = match_manual.iloc[0].get("Crédito", "")
            lancamentos.append({"Data": date_str, "Histórico": hist, "Valor": float(value_num), "Débito": deb, "Crédito": cred, "Fonte": "Entrada Manual", "DescricaoOriginal": hist, "MapeamentoUsado": "Entrada Manual (Histórico Direto)"})
    processed_file_json_path = os.path.join(input_dir if input_dir else PDF_FOLDER, "processed.json")
    if force and os.path.exists(processed_file_json_path):
        try: os.remove(processed_file_json_path); log_callback(f"🗑️  {processed_file_json_path} removido (force=True).")
        except OSError as e: log_callback(f"⚠️  Não foi possível remover {processed_file_json_path}: {e}")
    processed_filenames_set = set()
    if os.path.exists(processed_file_json_path):
        try:
            with open(processed_file_json_path, 'r', encoding='utf-8') as f: processed_filenames_set = set(json.load(f))
            log_callback(f"✅  {len(processed_filenames_set)} arquivo(s) já processado(s) anteriormente (de {processed_file_json_path}).")
        except (json.JSONDecodeError, FileNotFoundError):
            log_callback(f"⚠️  {processed_file_json_path} ausente ou corrompido; reiniciando lista de processados."); processed_filenames_set = set()
    else: log_callback(f"ℹ️  Arquivo {processed_file_json_path} não encontrado. Será criado um novo se houver processamento.")
    actual_files_to_process_paths = []
    if skip_file_processing: log_callback("⛔  Processamento de arquivos da pasta pulado (skip_file_processing=True).")
    elif selected_files:
        actual_files_to_process_paths = [f_path for f_path in selected_files if os.path.basename(f_path) not in processed_filenames_set]
        if len(actual_files_to_process_paths) < len(selected_files): log_callback(f"ℹ️  Dos {len(selected_files)} arquivos selecionados, {len(selected_files) - len(actual_files_to_process_paths)} já haviam sido processados.")
        if not actual_files_to_process_paths: log_callback("✅ Todos os arquivos selecionados já foram processados anteriormente.")
        else: log_callback(f"📁  Processando {len(actual_files_to_process_paths)} arquivo(s) selecionado(s) e ainda não processado(s): {[os.path.basename(p) for p in actual_files_to_process_paths]}")
    else:
        target_folder = input_dir if input_dir else PDF_FOLDER
        if not os.path.isdir(target_folder):
            log_callback(f"❌ ERRO: Diretório de entrada especificado '{target_folder}' não existe ou não é um diretório.")
            if lancamentos: _finalizar_e_salvar_csv(lancamentos, mapping_df, empresa, output_csv, processed_file_json_path, processed_filenames_set, log_callback)
            return
        log_callback(f"🔎 Verificando pasta '{target_folder}' por arquivos novos...")
        all_folder_files = []
        try: all_folder_files = [os.path.join(target_folder, f) for f in os.listdir(target_folder) if f.lower().endswith((".pdf", ".xls", ".xlsx"))]
        except FileNotFoundError:
            log_callback(f"❌ ERRO: Diretório de entrada '{target_folder}' não encontrado ao listar arquivos.")
            if lancamentos: _finalizar_e_salvar_csv(lancamentos, mapping_df, empresa, output_csv, processed_file_json_path, processed_filenames_set, log_callback)
            return
        actual_files_to_process_paths = [f_path for f_path in all_folder_files if os.path.basename(f_path) not in processed_filenames_set]
        if not actual_files_to_process_paths: log_callback(f"✅ Nenhum arquivo novo encontrado em '{target_folder}'.")
        else: log_callback(f"📁  Processando {len(actual_files_to_process_paths)} arquivo(s) novo(s) da pasta '{target_folder}': {[os.path.basename(p) for p in actual_files_to_process_paths]}")
    if not actual_files_to_process_paths and not lancamentos:
        log_callback("ℹ️  Nenhum arquivo novo para processar e nenhuma entrada manual inicial. Nada a fazer.")
        _finalizar_e_salvar_csv(lancamentos, mapping_df, empresa, output_csv, processed_file_json_path, processed_filenames_set, log_callback, verificar_lancamentos=False)
        return
    for full_file_path in actual_files_to_process_paths:
        file_name = os.path.basename(full_file_path)
        log_callback(f"\n▶️  Processando arquivo: {file_name}")
        file_ext = os.path.splitext(file_name)[1].lower()
        registros_brutos_do_arquivo = []
        if file_ext == '.pdf':
            texto_extraido_pdf = extract_text_from_pdf(full_file_path, log_callback=log_callback)
            if texto_extraido_pdf and texto_extraido_pdf.strip():
                log_callback(f"   📄 Texto extraído do PDF '{file_name}'. Enviando para classificação de linhas...")
                json_resposta_gemini = classify_lines(texto_extraido_pdf)
                registros_brutos_do_arquivo = parse_classification(json_resposta_gemini)
                if not registros_brutos_do_arquivo: log_callback(f"   ⚠️ Gemini não retornou transações válidas para '{file_name}' ou o JSON estava malformado/vazio.")
            else: pass
        elif file_ext in ['.xls', '.xlsx']:
            log_callback(f"   📄 Processando arquivo Excel: {file_name}")
            try: registros_brutos_do_arquivo = process_excel(full_file_path)
            except Exception as e_excel:
                log_callback(f"   ❌ Erro crítico ao processar Excel '{file_name}': {e_excel}")
                import traceback; log_callback(traceback.format_exc()); registros_brutos_do_arquivo = []
        else: log_callback(f"   ⚠️ Formato de arquivo não suportado (pulando): {file_name}"); continue
        log_callback(f"   ℹ️ {len(registros_brutos_do_arquivo)} registros brutos encontrados em '{file_name}'.")
        for idx_reg, reg_bruto in enumerate(registros_brutos_do_arquivo):
            descricao_original = str(reg_bruto.get('description', '')).strip(); data_lancamento_str = str(reg_bruto.get('date', '')).strip(); valor_bruto = reg_bruto.get('value')
            valor_numerico = 0.0
            if isinstance(valor_bruto, (int, float)): valor_numerico = float(valor_bruto)
            elif isinstance(valor_bruto, str):
                try:
                    v_str_limpo = valor_bruto.replace('R$', '').strip()
                    if ',' in v_str_limpo and '.' in v_str_limpo and v_str_limpo.rfind('.') < v_str_limpo.rfind(','): v_str_limpo = v_str_limpo.replace('.', '')
                    v_str_limpo = v_str_limpo.replace(',', '.')
                    valor_numerico = float(v_str_limpo)
                except ValueError: log_callback(f"   ⚠️ Valor string inválido '{valor_bruto}' no registro {idx_reg+1} de '{file_name}'; definindo como 0.0.")
            else: log_callback(f"   ⚠️ Tipo de valor desconhecido '{valor_bruto}' (tipo: {type(valor_bruto)}) no registro {idx_reg+1} de '{file_name}'; definindo como 0.0.")
            if not descricao_original: log_callback(f"   ⚠️ Registro {idx_reg+1} de '{file_name}' sem descrição. Pulando."); continue
            log_callback(f"   ↪️ Item {idx_reg+1}: '{descricao_original}' | Data: '{data_lancamento_str}' | Valor Bruto: {valor_bruto} -> Valor Num: {valor_numerico:.2f}")
            linha_mapeamento_escolhida = None
            match_exato_df = mapping_df[mapping_df['Descrição'].astype(str).str.strip() == descricao_original]
            if len(match_exato_df) == 1:
                linha_mapeamento_escolhida = match_exato_df.iloc[0]; log_callback(f"     ✓ Match Exato encontrado para: '{linha_mapeamento_escolhida['Descrição']}'")
            elif len(match_exato_df) > 1 and choose_cb:
                log_callback(f"     ❗ Múltiplos matches exatos para '{descricao_original}'. Solicitando escolha do usuário...")
                idx_escolhido = choose_cb(descricao_original, data_lancamento_str, valor_numerico, [(idx, 100.0) for idx in match_exato_df.index], mapping_df)
                if idx_escolhido is not None and idx_escolhido in mapping_df.index: linha_mapeamento_escolhida = mapping_df.loc[idx_escolhido]
            if linha_mapeamento_escolhida is None:
                matches_substring = substring_matches(descricao_original, mapping_df, min_len=15, log_callback=log_callback)
                if len(matches_substring) == 1:
                    linha_mapeamento_escolhida = mapping_df.loc[matches_substring[0][0]]; log_callback(f"     ✓ Match por Substring para '{descricao_original}': Mapeamento '{linha_mapeamento_escolhida['Descrição']}'")
                elif len(matches_substring) > 1 and choose_cb:
                    log_callback(f"     ❗ Múltiplos matches por substring para '{descricao_original}'. Solicitando escolha do usuário...")
                    idx_escolhido = choose_cb(descricao_original, data_lancamento_str, valor_numerico, matches_substring, mapping_df)
                    if idx_escolhido is not None and idx_escolhido in mapping_df.index: linha_mapeamento_escolhida = mapping_df.loc[idx_escolhido]
            if linha_mapeamento_escolhida is None:
                matches_fuzzy = find_all_matches(descricao_original, mapping_df, threshold=80, log_callback=log_callback)
                if len(matches_fuzzy) == 1:
                    linha_mapeamento_escolhida = mapping_df.loc[matches_fuzzy[0][0]]; log_callback(f"     ✓ Match por Similaridade para '{descricao_original}': Mapeamento '{linha_mapeamento_escolhida['Descrição']}' (Score: {matches_fuzzy[0][1]:.0f})")
                elif len(matches_fuzzy) > 1 and choose_cb:
                    log_callback(f"     ❗ Múltiplos matches por similaridade para '{descricao_original}'. Solicitando escolha do usuário...")
                    idx_escolhido = choose_cb(descricao_original, data_lancamento_str, valor_numerico, matches_fuzzy, mapping_df)
                    if idx_escolhido is not None and idx_escolhido in mapping_df.index: linha_mapeamento_escolhida = mapping_df.loc[idx_escolhido]
            if linha_mapeamento_escolhida is None and missing_cb:
                log_callback(f"     ❓ Nenhum match encontrado para '{descricao_original}'. Solicitando dados para novo mapeamento ao usuário...")
                dados_novo_mapa = missing_cb(descricao_original, data_lancamento_str, valor_numerico)
                if dados_novo_mapa and len(dados_novo_mapa) == 3 and dados_novo_mapa[0]:
                    hist, deb, cred = dados_novo_mapa
                    nova_linha_mapa = pd.DataFrame([{"Descrição": descricao_original, "Histórico": hist, "Débito": deb, "Crédito": cred}])
                    mapping_df = pd.concat([mapping_df, nova_linha_mapa], ignore_index=True); save_mapping_db(mapping_df, empresa); log_callback(f"     ➕ Novo mapeamento para '{descricao_original}' adicionado e salvo."); linha_mapeamento_escolhida = mapping_df.iloc[-1]
                else: log_callback(f"     ⚠️ Usuário cancelou ou não forneceu histórico para novo mapeamento de '{descricao_original}'.")
            if linha_mapeamento_escolhida is not None:
                lancamentos.append({"Data": data_lancamento_str, "Histórico": linha_mapeamento_escolhida["Histórico"], "Valor": valor_numerico, "Débito": linha_mapeamento_escolhida.get("Débito", ""), "Crédito": linha_mapeamento_escolhida.get("Crédito", ""), "Fonte": file_name, "DescricaoOriginal": descricao_original, "MapeamentoUsado": linha_mapeamento_escolhida["Descrição"]})
            else: lancamentos.append({"Data": data_lancamento_str, "Histórico": f"NÃO MAPEADO: {descricao_original[:60]}...", "Valor": valor_numerico, "Débito": "", "Crédito": "", "Fonte": file_name, "DescricaoOriginal": descricao_original, "MapeamentoUsado": "NENHUM"})
        processed_filenames_set.add(file_name)
    _finalizar_e_salvar_csv(lancamentos, mapping_df, empresa, output_csv, processed_file_json_path, processed_filenames_set, log_callback)

def _finalizar_e_salvar_csv(lancamentos, mapping_df, empresa, output_csv, processed_file_json_path, processed_filenames_set, log_callback, verificar_lancamentos=True):
    log_callback(f"💾 Salvando base de mapeamento atualizada para '{empresa}' (se houver mudanças)...")
    save_mapping_db(mapping_df, empresa, log_callback=log_callback)
    log_callback(f"💾 Salvando lista de arquivos processados em '{processed_file_json_path}'...")
    try:
        with open(processed_file_json_path, 'w', encoding='utf-8') as f: json.dump(sorted(list(processed_filenames_set)), f, ensure_ascii=False, indent=2)
    except IOError as e: log_callback(f"⚠️  Não foi possível salvar {os.path.basename(processed_file_json_path)}: {e}")
    if verificar_lancamentos and not lancamentos:
        log_callback("ℹ️ Nenhum lançamento foi processado ou gerado. CSV final não será criado."); log_callback("--- Pipeline Concluído (sem CSV gerado) ---"); return
    if lancamentos:
        log_callback(f"📊 Gerando CSV final com {len(lancamentos)} lançamentos...")
        df_out = pd.DataFrame(lancamentos)
        
        # --- ALTERAÇÃO 3: Definir as colunas para o CSV final ---
        colunas_finais_csv = ["Data", "Histórico", "Valor", "Débito", "Crédito"]
        
        for col in colunas_finais_csv:
            if col not in df_out.columns:
                df_out[col] = "" if col != "Valor" else 0.0
        
        df_out_csv = df_out[colunas_finais_csv]

        df_out_csv = df_out_csv.copy()
        df_out_csv.loc[:, "Valor"] = pd.to_numeric(df_out_csv["Valor"], errors='coerce').fillna(0.0).abs()

        try:
            df_out_csv.to_csv(output_csv, index=False, sep=';', decimal=',', encoding='utf-8-sig')
            log_callback(f"✅ CSV final salvo com sucesso em: {output_csv}")
        except IOError as e:
            log_callback(f"❌ ERRO CRÍTICO AO SALVAR CSV FINAL em '{output_csv}': {e}")
            log_callback("   Verifique as permissões de escrita, se o arquivo está aberto por outro programa, ou o caminho.")
    else:
        log_callback("ℹ️ Nenhum lançamento para incluir no CSV final.")
    log_callback("--- Pipeline Concluído ---")
