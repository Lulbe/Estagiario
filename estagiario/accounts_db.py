from __future__ import annotations
import os
import pandas as pd
import unicodedata
import re
from .config import PLANS_DIR, DEFAULT_CHART_OF_ACCOUNTS

_CACHE: dict[str, dict] = {}

def _normalize(txt: str) -> str:
    if not isinstance(txt, str): return ""
    txt = txt.strip().lower()
    txt = unicodedata.normalize("NFKD", txt)
    return "".join(ch for ch in txt if not unicodedata.combining(ch))

_digits_re = re.compile(r"\d+")
def _digits_only(s: str) -> str:
    if not isinstance(s, str):
        s = "" if s is None else str(s)
    return "".join(_digits_re.findall(s))

def _resolve_company_plan_path(company: str) -> str:
    if not company:
        return DEFAULT_CHART_OF_ACCOUNTS if DEFAULT_CHART_OF_ACCOUNTS and os.path.exists(DEFAULT_CHART_OF_ACCOUNTS) else ""
    for ext in (".xlsx", ".xls", ".csv"):
        p = os.path.join(PLANS_DIR, f"{company}{ext}")
        if os.path.exists(p):
            return p
    if DEFAULT_CHART_OF_ACCOUNTS and os.path.exists(DEFAULT_CHART_OF_ACCOUNTS):
        return DEFAULT_CHART_OF_ACCOUNTS
    return ""

def _try_parse_g3_layout(df_raw: pd.DataFrame) -> pd.DataFrame | None:
    import unicodedata as _ud
    def norm(s: str) -> str:
        s = str(s).strip().lower()
        s = _ud.normalize("NFKD", s)
        return "".join(ch for ch in s if not _ud.combining(ch))

    look_rows = df_raw.head(100)
    for ridx, row in look_rows.iterrows():
        normalized = {i: norm(v) for i, v in enumerate(row.values.tolist()) if str(v).strip() and str(v).strip() != 'nan'}
        code_col = next((i for i,v in normalized.items() if v in ("codigo","código","cod","conta","plano","reduzido")), None)
        desc_col = next((i for i,v in normalized.items() if v in ("descricao","descrição","nome","titulo","título")), None)
        class_col = next((i for i,v in normalized.items() if v in ("classificacao","classificação","classificao","classe","grupo")), None)
        if code_col is not None and desc_col is not None:
            use_cols = [code_col, desc_col] + ([class_col] if class_col is not None else [])
            df = df_raw.iloc[ridx+1:, use_cols].copy()
            df.columns = ["codigo","nome"] + (["classificacao"] if class_col is not None else [])
            return df
    return None

def load_accounts(company: str | None) -> pd.DataFrame:
    key = (company or "__DEFAULT__")
    path = _resolve_company_plan_path(company or "")
    if not path:
        raise FileNotFoundError(
            f"Plano de contas não encontrado para empresa '{company}'. "
            f"Crie em: {PLANS_DIR}/<EMPRESA>.xlsx (ou .csv)"
        )
    mtime = os.path.getmtime(path)
    cache = _CACHE.get(key)
    if cache and cache["path"] == path and cache["mtime"] == mtime:
        return cache["df"]

    ext = os.path.splitext(path)[1].lower()
    if ext in (".xlsx", ".xls"):
        df_raw = pd.read_excel(path, dtype=str)
    else:
        df_raw = pd.read_csv(path, dtype=str, sep=None, engine="python")

    parsed = _try_parse_g3_layout(df_raw)
    if parsed is None:
        df = df_raw.copy()
        cols = {c.lower().strip(): c for c in df.columns}
        def pick(*opts):
            for o in opts:
                if o in cols: return cols[o]
            return None
        c_codigo = pick("codigo","código","conta","cod","plano","reduzido")
        c_nome   = pick("nome","descricao","descrição","titulo","título")
        c_class  = pick("classificacao","classificação","classificao","classe","grupo")
        if not c_codigo or not c_nome:
            if df.shape[1] >= 2:
                df = df.iloc[:, :2].copy()
                df.columns = ["codigo","nome"]
                parsed = df
            else:
                raise ValueError("Não foi possível identificar colunas de 'codigo' e 'nome' no plano de contas.")
        else:
            payload = {
                "codigo": df[c_codigo].astype(str).str.strip(),
                "nome":   df[c_nome].astype(str).str.strip(),
            }
            if c_class:
                payload["classificacao"] = df[c_class].astype(str).str.strip()
            parsed = pd.DataFrame(payload)

    parsed = parsed.fillna("")
    parsed["codigo"] = parsed["codigo"].map(_digits_only)
    parsed = parsed[(parsed["codigo"].str.strip()!="") & (parsed["nome"].str.strip()!="")]

    if "classificacao" not in parsed.columns:
        parsed["classificacao"] = ""

    parsed["reduzido"] = ""
    parsed["display"]  = parsed["codigo"].str.strip() + " — " + parsed["nome"].str.strip() + parsed["classificacao"].apply(lambda c: f" — {c}" if str(c).strip() else "")
    parsed["__norm"]   = (parsed["codigo"].fillna("") + " " + parsed["nome"].fillna("") + " " + parsed["classificacao"].fillna("")).map(_normalize)

    _CACHE[key] = {"df": parsed, "path": path, "mtime": mtime}
    return parsed

def search_accounts(company: str | None, query: str, limit: int = 50) -> list[dict]:
    df = load_accounts(company)
    q = _normalize(query)
    if not q:
        return df.head(limit).to_dict("records")
    return df[df["__norm"].str.contains(q, na=False)].head(limit).to_dict("records")