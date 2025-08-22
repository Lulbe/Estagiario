import tkinter as tk
from tkinter import ttk, messagebox
import re
from .accounts_db import search_accounts

class AccountPickerDialog(tk.Toplevel):
    def __init__(self, parent, company: str | None, get_target_entry_callable):
        super().__init__(parent)
        self.title("Plano de Contas")
        self.transient(parent)
        self.grab_set()
        self.company = company
        self.get_target_entry_callable = get_target_entry_callable
        self.result = None

        self.var_q = tk.StringVar()
        frm = ttk.Frame(self); frm.pack(fill="both", expand=True, padx=10, pady=10)

        row1 = ttk.Frame(frm); row1.pack(fill="x")
        ttk.Label(row1, text="Buscar:").pack(side="left")
        ent = ttk.Entry(row1, textvariable=self.var_q)
        ent.pack(side="left", fill="x", expand=True, padx=6)
        ttk.Button(row1, text="Pesquisar", command=self._refresh).pack(side="left")

        self.tree = ttk.Treeview(frm, columns=("codigo","nome","classificacao"), show="headings", height=14)
        self.tree.heading("codigo", text="Código"); self.tree.column("codigo", width=140, anchor="w")
        self.tree.heading("nome",   text="Nome");   self.tree.column("nome", width=360, anchor="w")
        self.tree.heading("classificacao", text="Classificação"); self.tree.column("classificacao", width=180, anchor="w")
        self.tree.pack(fill="both", expand=True, pady=(6,0))

        row2 = ttk.Frame(frm); row2.pack(fill="x", pady=(6,0))
        ttk.Button(row2, text="Selecionar", command=self._on_select).pack(side="right")
        ttk.Button(row2, text="Fechar", command=self.destroy).pack(side="right", padx=6)

        ent.bind("<Return>", lambda e: self._refresh())
        self.tree.bind("<Double-1>", lambda e: self._on_select())

        self._refresh()
        ent.focus_set()

    def _refresh(self):
        q = self.var_q.get()
        try:
            rows = search_accounts(self.company, q, limit=200)
        except Exception as e:
            messagebox.showerror("Plano de Contas", f"Erro ao pesquisar: {e}")
            rows = []
        self.tree.delete(*self.tree.get_children())
        for r in rows:
            self.tree.insert("", "end", values=(r.get("codigo",""), r.get("nome",""), r.get("classificacao","")))

    def _on_select(self):
        sel = self.tree.selection()
        if not sel: return
        codigo, nome, _ = self.tree.item(sel[0], "values")
        codigo_digits = re.sub(r"\D", "", str(codigo))
        self.result = {"codigo": codigo_digits, "nome": nome}
        entry = self.get_target_entry_callable() if self.get_target_entry_callable else None
        if entry is not None:
            entry.delete(0, "end")
            entry.insert(0, codigo_digits)
        self.destroy()

class AccountInlineSelector(ttk.Frame):
    def __init__(self, parent, company: str | None, get_target_entry_callable):
        super().__init__(parent)
        self.company = company
        self.get_target_entry_callable = get_target_entry_callable

        ttk.Label(self, text="Plano de contas:").pack(side="left")
        self.var_combo = tk.StringVar()
        self.combo = ttk.Combobox(self, textvariable=self.var_combo, width=60)
        self.combo.pack(side="left", fill="x", expand=True, padx=6)
        ttk.Button(self, text="🔎 Procurar…", command=self._open_picker).pack(side="left")

        self.combo.bind("<KeyRelease>", self._on_combo_type)
        self.combo.bind("<<ComboboxSelected>>", self._combo_selected)

    def _on_combo_type(self, event=None):
        q = self.var_combo.get()
        try:
            rows = search_accounts(self.company, q, limit=30)
        except Exception:
            rows = []
        values = [f'{r.get("codigo","")} — {r.get("nome","")}' + (f' — {r.get("classificacao","")}' if r.get("classificacao","").strip() else "") for r in rows]
        self.combo["values"] = values
        try:
            self.combo.event_generate("<Down>")
        except Exception:
            pass

    def _combo_selected(self, event=None):
        txt = self.var_combo.get()
        codigo = txt.split("—", 1)[0].strip() if "—" in txt else txt.strip()
        import re
        codigo_digits = re.sub(r"\D", "", codigo)
        entry = self.get_target_entry_callable() if self.get_target_entry_callable else None
        if entry is not None:
            entry.delete(0, "end")
            entry.insert(0, codigo_digits)

    def _open_picker(self):
        dlg = AccountPickerDialog(self.winfo_toplevel(), self.company, self.get_target_entry_callable)
        self.winfo_toplevel().wait_window(dlg)
        if dlg.result:
            codigo = dlg.result["codigo"]
            entry = self.get_target_entry_callable() if self.get_target_entry_callable else None
            if entry is not None:
                entry.delete(0, "end")
                entry.insert(0, codigo)

def bind_f2_open_picker(root: tk.Widget, company: str | None, get_target_entry_callable):
    def _open(_event=None):
        dlg = AccountPickerDialog(root, company, get_target_entry_callable)
        root.wait_window(dlg)
    root.bind_all("<F2>", _open)