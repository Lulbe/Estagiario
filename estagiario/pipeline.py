# estagiario/pipeline.py
from __future__ import annotations
import os
import json
import pandas as pd
from datetime import datetime
from typing import List, Dict

from .config import MAPPING_XLSX, GEMINI_API_KEY, PDF_FOLDER
from .pdf_utils import extract_text_from_pdf
from .nlp_utils import classify_lines, parse_classification
from .mapping_db import load_mapping_db, save_mapping_db
from .match_utils import find_all_matches, substring_matches


def _derive_output_filename(empresa: str, lancamentos: List[Dict], base_dir: str) -> str:
    """
    Gera nome do CSV a partir das datas dos lançamentos.
    - Mesmo mês/ano -> Empresa_YYYY-MM.csv
    - Meses diferentes no mesmo ano -> Empresa_YYYY.csv
    - Anos diferentes -> Empresa_YYYY-YYYY.csv (min–max)
    - Sem datas válidas -> Empresa.csv
    """
    def parse_dt(s: str):
        try:
            return datetime.strptime(s.strip(), "%d/%m/%Y")
        except Exception:
            return None

    dts: list[datetime] = []
    for x in lancamentos:
        s = x.get("Data") or x.get("date") or ""
        dt = parse_dt(str(s))
        if dt is not None:
            dts.append(dt)

    if not dts:
        fname = f"{empresa}.csv"
    else:
        years = sorted({d.year for d in dts})
        if len(years) == 1:
            months = sorted({(d.year, d.month) for d in dts})
            if len(months) == 1:
                y, m = months[0]
                fname = f"{empresa}_{y:04d}-{m:02d}.csv"
            else:
                fname = f"{empresa}_{years[0]:04d}.csv"
        else:
            fname = f"{empresa}_{years[0]:04d}-{years[-1]:04d}.csv"

    # limpa caracteres inválidos para nomes de arquivo (Windows)
    fname = "".join(ch for ch in fname if ch not in '\\/:*?"<>|').strip()
    return os.path.join(base_dir, fname)


def process_excel(path: str) -> list[dict]:
    log_callback = getattr(process_excel, 'log_callback', print)
    ext = os.path.splitext(path)[1].lower()
    engine = "xlrd" if ext == ".xls" else "openpyxl"
    try:
        df = pd.read_excel(path, engine=engine)
    except Exception as e:
        log_callback(f"   ❌ Erro lendo Excel '{os.path.basename(path)}': {e}")
        return []

    cols = [c.strip() for c in df.columns]
    df.columns = cols

    # normalização básica
    col_map = {}
    for c in df.columns:
        cl = c.lower()
        if "data" == cl or cl.startswith("data"):
            col_map[c] = "Data"
        elif "descricao" in cl or "descrição" in cl or "historico" in cl or "histórico" in cl:
            col_map[c] = "Descrição"
        elif "valor" in cl:
            col_map[c] = "Valor"
    df = df.rename(columns=col_map)

    if "Data" not in df.columns: df["Data"] = ""
    if "Descrição" not in df.columns: df["Descrição"] = ""
    if "Valor" not in df.columns: df["Valor"] = 0.0

    def clean_value(v):
        if isinstance(v, (int, float)):
            return float(v)
        s = str(v)
        if "," in s and "." in s and s.rfind(".") < s.rfind(","):
            s = s.replace(".", "").replace(",", ".")
        elif "," in s:
            s = s.replace(",", ".")
        try:
            return float(s)
        except Exception:
            return 0.0

    df["Valor"] = df["Valor"].apply(clean_value)
    return (
        df[["Data", "Descrição", "Valor"]]
        .rename(columns={"Data": "date", "Descrição": "description", "Valor": "value"})
        .to_dict("records")
    )


def _finalizar_e_salvar_csv(
    lancamentos,
    mapping_df,
    empresa,
    output_csv,
    processed_file_json_path,
    processed_filenames_set,
    log_callback,
    verificar_lancamentos: bool = True,
):
    log_callback(f"💾 Salvando base de mapeamento para '{empresa}' (se houver mudanças)...")
    save_mapping_db(mapping_df, empresa, log_callback=log_callback)

    log_callback(f"💾 Gravando lista de arquivos processados em '{processed_file_json_path}'...")
    try:
        with open(processed_file_json_path, "w", encoding="utf-8") as f:
            json.dump(sorted(list(processed_filenames_set)), f, ensure_ascii=False, indent=2)
    except IOError as e:
        log_callback(f"⚠️  Não foi possível salvar {os.path.basename(processed_file_json_path)}: {e}")

    if verificar_lancamentos and not lancamentos:
        log_callback("ℹ️ Nenhum lançamento foi processado ou gerado. Encerrando sem CSV.")
        log_callback("--- Pipeline Concluído (sem CSV gerado) ---")
        return

    if lancamentos:
        log_callback(f"📊 Gerando CSV final com {len(lancamentos)} lançamentos...")
        df_out = pd.DataFrame(lancamentos)

        # garante colunas
        cols_final = ["Data", "Histórico", "Valor", "Débito", "Crédito"]
        for col in cols_final:
            if col not in df_out.columns:
                df_out[col] = "" if col != "Valor" else 0.0

        df_csv = df_out[cols_final].copy()
        df_csv.loc[:, "Valor"] = pd.to_numeric(df_csv["Valor"], errors="coerce").fillna(0.0).abs()

        # nome final baseado nas datas dos lançamentos
        if not output_csv or not output_csv.strip():
            base_dir = os.path.dirname(processed_file_json_path) or os.getcwd()
            output_csv = _derive_output_filename(empresa, df_csv.to_dict(orient="records"), base_dir)
            log_callback(f"🧾 Nome derivado do período: {os.path.basename(output_csv)}")

        try:
            df_csv.to_csv(output_csv, index=False, sep=";", decimal=",", encoding="utf-8-sig")
            log_callback(f"✅ CSV final salvo em: {output_csv}")
        except IOError as e:
            log_callback(f"❌ ERRO AO SALVAR CSV '{output_csv}': {e}")
            log_callback("   Verifique permissões, arquivo aberto em outro programa ou caminho inválido.")
    else:
        log_callback("ℹ️ Nenhum lançamento para incluir no CSV final.")

    log_callback("--- Pipeline Concluído ---")


def process_pdfs(
    empresa: str,
    input_dir: str,
    output_csv: str,
    force: bool = False,
    log_callback=print,
    missing_cb=None,
    choose_cb=None,
    manual_entries: list[dict] | None = None,
    skip_file_processing: bool = False,
    selected_files: list[str] | None = None,
):
    if not GEMINI_API_KEY:
        log_callback("ERRO: GEMINI_API_KEY não configurada em config.py / .env.")
        return

    log_callback(f"--- Iniciando Pipeline para Empresa: {empresa} ---")
    log_callback(f"🔄 Carregando mapeamento de '{MAPPING_XLSX}' para: {empresa}")
    mapping_df = load_mapping_db(empresa, log_callback=log_callback)
    if mapping_df.empty:
        log_callback("⚠️  Nenhum mapeamento encontrado. Alguns lançamentos pedirão novo mapeamento.")

    lancamentos: list[dict] = []

    # Injeção de lançamentos manuais (da GUI)
    if manual_entries:
        log_callback(f"✍️  Injetando {len(manual_entries)} lançamentos manuais...")
        for entry in manual_entries:
            hist = entry.get("histórico", "")
            date_str = entry.get("date", "")
            value_num = float(entry.get("value", 0))
            match_manual = mapping_df[
                mapping_df["Histórico"].astype(str).str.strip().str.lower()
                == str(hist).strip().lower()
            ]
            deb = match_manual.iloc[0].get("Débito", "") if not match_manual.empty else ""
            cred = match_manual.iloc[0].get("Crédito", "") if not match_manual.empty else ""
            lancamentos.append(
                {
                    "Data": date_str,
                    "Histórico": hist,
                    "Valor": value_num,
                    "Débito": deb,
                    "Crédito": cred,
                    "MapeamentoUsado": "Entrada Manual (Histórico Direto)",
                }
            )

    # Controle de arquivos já processados
    processed_file_json_path = os.path.join(input_dir if input_dir else PDF_FOLDER, "processed.json")
    if force and os.path.exists(processed_file_json_path):
        try:
            os.remove(processed_file_json_path)
            log_callback(f"🗑️  {processed_file_json_path} removido (force=True).")
        except OSError as e:
            log_callback(f"⚠️  Não foi possível remover {processed_file_json_path}: {e}")

    processed_filenames_set: set[str] = set()
    if os.path.exists(processed_file_json_path):
        try:
            with open(processed_file_json_path, "r", encoding="utf-8") as f:
                processed_filenames_set = set(json.load(f))
            log_callback(f"✅  {len(processed_filenames_set)} arquivo(s) já processado(s) anteriormente.")
        except (json.JSONDecodeError, FileNotFoundError):
            log_callback(f"⚠️  {processed_file_json_path} ausente/corrompido; iniciando lista vazia.")
            processed_filenames_set = set()
    else:
        log_callback(f"ℹ️  {processed_file_json_path} não encontrado; será criado ao final.")

    # Quais arquivos processar
    actual_files_to_process_paths: list[str] = []
    if skip_file_processing:
        log_callback("⛔  Pulando leitura de arquivos (skip_file_processing=True).")
    elif selected_files:
        actual_files_to_process_paths = [
            p for p in selected_files if os.path.basename(p) not in processed_filenames_set
        ]
        if len(actual_files_to_process_paths) < len(selected_files):
            log_callback(
                f"ℹ️  {len(selected_files) - len(actual_files_to_process_paths)} arquivo(s) já haviam sido processados."
            )
        if not actual_files_to_process_paths:
            log_callback("✅ Todos os arquivos selecionados já foram processados anteriormente.")
    else:
        target_folder = input_dir if input_dir else PDF_FOLDER
        if not os.path.isdir(target_folder):
            log_callback(f"❌ Diretório de entrada '{target_folder}' não existe.")
            _finalizar_e_salvar_csv(
                lancamentos,
                mapping_df,
                empresa,
                output_csv,
                processed_file_json_path,
                processed_filenames_set,
                log_callback,
                verificar_lancamentos=False,
            )
            return

        log_callback(f"🔎 Verificando pasta '{target_folder}' por arquivos novos...")
        try:
            all_folder_files = [
                os.path.join(target_folder, f)
                for f in os.listdir(target_folder)
                if f.lower().endswith((".pdf", ".xls", ".xlsx"))
            ]
        except FileNotFoundError:
            log_callback(f"❌ Diretório '{target_folder}' não encontrado ao listar.")
            _finalizar_e_salvar_csv(
                lancamentos,
                mapping_df,
                empresa,
                output_csv,
                processed_file_json_path,
                processed_filenames_set,
                log_callback,
                verificar_lancamentos=False,
            )
            return

        actual_files_to_process_paths = [
            p for p in all_folder_files if os.path.basename(p) not in processed_filenames_set
        ]
        if not actual_files_to_process_paths:
            log_callback("✅ Nenhum arquivo novo para processar.")

    # Processamento dos arquivos
    for full_file_path in actual_files_to_process_paths:
        file_name = os.path.basename(full_file_path)
        file_ext = os.path.splitext(file_name)[1].lower()
        log_callback(f"📄 Lendo: {file_name}")

        registros_brutos: list[dict] = []
        if file_ext == ".pdf":
            try:
                texto = extract_text_from_pdf(full_file_path)
            except Exception as e_pdf:
                log_callback(f"   ❌ Erro ao extrair PDF '{file_name}': {e_pdf}")
                texto = ""
            if texto.strip():
                try:
                    json_str = classify_lines(texto)
                except Exception as e_nlp:
                    log_callback(f"   ❌ Falha no Gemini '{file_name}': {e_nlp}")
                    json_str = ""
                registros_brutos = parse_classification(json_str)
                if not registros_brutos:
                    log_callback(f"   ⚠️ Modelo não retornou entradas válidas para '{file_name}'.")
        elif file_ext in [".xls", ".xlsx"]:
            log_callback(f"   📄 Planilha: {file_name}")
            try:
                registros_brutos = process_excel(full_file_path)
            except Exception as e_excel:
                log_callback(f"   ❌ Erro crítico na planilha '{file_name}': {e_excel}")
                registros_brutos = []
        else:
            log_callback(f"   ⚠️ Formato não suportado: {file_name}")
            continue

        log_callback(f"   ℹ️ {len(registros_brutos)} registros brutos em '{file_name}'.")

        # Normaliza e casa com o mapeamento
        for reg in registros_brutos:
            descricao_original = str(reg.get("description", "")).strip()
            data_str = str(reg.get("date", "")).strip()
            valor_bruto = reg.get("value", 0.0)
            try:
                valor_numerico = float(valor_bruto)
            except Exception:
                try:
                    valor_numerico = float(str(valor_bruto).replace(".", "").replace(",", "."))
                except Exception:
                    valor_numerico = 0.0

            candidatos = find_all_matches(mapping_df, descricao_original)
            if candidatos:
                melhor_idx = candidatos[0][0]
                linha = mapping_df.loc[melhor_idx]
                hist = linha.get("Histórico", "")
                deb = linha.get("Débito", "")
                cred = linha.get("Crédito", "")
                lancamentos.append(
                    {
                        "Data": data_str,
                        "Histórico": hist,
                        "Valor": valor_numerico,
                        "Débito": deb,
                        "Crédito": cred,
                        "MapeamentoUsado": f"Match direto: {melhor_idx}",
                    }
                )
            else:
                substr = substring_matches(mapping_df, descricao_original)
                if substr:
                    melhor_idx = substr[0][0]
                    linha = mapping_df.loc[melhor_idx]
                    hist = linha.get("Histórico", "")
                    deb = linha.get("Débito", "")
                    cred = linha.get("Crédito", "")
                    lancamentos.append(
                        {
                            "Data": data_str,
                            "Histórico": hist,
                            "Valor": valor_numerico,
                            "Débito": deb,
                            "Crédito": cred,
                            "MapeamentoUsado": f"Substring: {melhor_idx}",
                        }
                    )
                else:
                    if choose_cb and missing_cb:
                        chosen_idx = None
                        if candidatos:
                            chosen_idx = choose_cb(
                                descricao_original, data_str, valor_numerico, candidatos, mapping_df
                            )
                        if chosen_idx is None:
                            res = missing_cb(descricao_original, data_str, valor_numerico)
                            if res:
                                hist_new, d_new, c_new = res
                                novo = {
                                    "Descrição": descricao_original,
                                    "Histórico": hist_new,
                                    "Débito": d_new,
                                    "Crédito": c_new,
                                }
                                mapping_df = pd.concat([mapping_df, pd.DataFrame([novo])], ignore_index=True)
                                lancamentos.append(
                                    {
                                        "Data": data_str,
                                        "Histórico": hist_new,
                                        "Valor": valor_numerico,
                                        "Débito": d_new,
                                        "Crédito": c_new,
                                        "MapeamentoUsado": "Novo (GUI)",
                                    }
                                )
                                continue
                        if chosen_idx is not None:
                            linha = mapping_df.loc[chosen_idx]
                            hist = linha.get("Histórico", "")
                            deb = linha.get("Débito", "")
                            cred = linha.get("Crédito", "")
                            lancamentos.append(
                                {
                                    "Data": data_str,
                                    "Histórico": hist,
                                    "Valor": valor_numerico,
                                    "Débito": deb,
                                    "Crédito": cred,
                                    "MapeamentoUsado": f"Escolhido GUI: {chosen_idx}",
                                }
                            )
                    else:
                        lancamentos.append(
                            {
                                "Data": data_str,
                                "Histórico": "NÃO MAPEADO",
                                "Valor": valor_numerico,
                                "Débito": "",
                                "Crédito": "",
                                "MapeamentoUsado": "Sem GUI",
                            }
                        )

        processed_filenames_set.add(file_name)

    _finalizar_e_salvar_csv(
        lancamentos,
        mapping_df,
        empresa,
        output_csv,
        processed_file_json_path,
        processed_filenames_set,
        log_callback,
        verificar_lancamentos=True,
    )
