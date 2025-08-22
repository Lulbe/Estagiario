from __future__ import annotations
import os
from datetime import datetime
from collections import defaultdict

def _parse_date_any(s: str) -> datetime | None:
    if not s: return None
    s = str(s).strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d/%m/%y", "%Y/%m/%d"):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            pass
    try:
        return datetime.fromisoformat(s)
    except Exception:
        return None

def build_output_filename(empresa: str, records: list[dict], out_dir: str) -> str:
    empresa_clean = (empresa or "SemEmpresa").strip().replace(os.sep, "-")
    meses = defaultdict(set)
    anos  = set()
    for r in records or []:
        d = _parse_date_any(r.get("date", "")) or None
        if d:
            anos.add(d.year)
            meses[d.year].add(d.month)
    if not anos:
        today = datetime.today()
        anos = {today.year}
        meses[today.year].add(today.month)
    if len(anos) == 1:
        ano = list(anos)[0]
        all_months = set()
        for mset in meses.values():
            all_months |= mset
        if len(all_months) == 1:
            mm = list(all_months)[0]
            fname = f"{empresa_clean} - {ano:04d}-{mm:02d}.csv"
        else:
            fname = f"{empresa_clean} - {ano:04d}.csv"
    else:
        ano_min, ano_max = min(anos), max(anos)
        if ano_min == ano_max:
            fname = f"{empresa_clean} - {ano_min:04d}.csv"
        else:
            fname = f"{empresa_clean} - {ano_min:04d}-{ano_max:04d}.csv"
    return os.path.join(out_dir, fname)