# -*- coding: utf-8 -*-
import os, sys, types, importlib.util, tkinter as tk
from tkinter import ttk, filedialog, messagebox
import re, threading, queue
import pandas as pd

# ===================== Dynamic package loader (Solution A) =====================
def _load_estagiario_from_dir(est_dir: str):
    """
    Cria um pacote 'estagiario' em runtime (mesmo sem __init__.py) e carrega
    submódulos necessários a partir dos arquivos .py naquele diretório.
    Retorna as referências necessárias ao GUI.
    """
    pkg_name = "estagiario"
    if not os.path.isdir(est_dir):
        raise FileNotFoundError(est_dir)

    if pkg_name not in sys.modules:
        pkg = types.ModuleType(pkg_name)
        pkg.__path__ = [est_dir]  # type: ignore[attr-defined]
        sys.modules[pkg_name] = pkg

    def _load(mod_name):
        full = f"{pkg_name}.{mod_name}"
        mod_path = os.path.join(est_dir, f"{mod_name}.py")
        if not os.path.isfile(mod_path):
            raise ImportError(f"Arquivo não encontrado: {mod_path}")
        spec = importlib.util.spec_from_file_location(full, mod_path)
        module = importlib.util.module_from_spec(spec)
        assert spec and spec.loader
        spec.loader.exec_module(module)  # type: ignore[attr-defined]
        sys.modules[full] = module
        return module

    pipeline = _load("pipeline")
    config = _load("config")
    mapping_db = _load("mapping_db")
    account_picker = _load("gui_account_picker")
    for opt in ("accounts_db", "nlp_utils", "pdf_utils", "match_utils"):
        try: _load(opt)
        except Exception: pass

    return (
        pipeline.process_pdfs,
        config.MAPPING_XLSX, config.GEMINI_API_KEY, config.PDF_FOLDER,
        mapping_db.load_mapping_db, mapping_db.save_mapping_db,
        account_picker.AccountInlineSelector, account_picker.bind_f2_open_picker,
    )

def _resolve_and_import():
    try:
        from estagiario.pipeline import process_pdfs  # type: ignore
        from estagiario.config import MAPPING_XLSX, GEMINI_API_KEY, PDF_FOLDER  # type: ignore
        from estagiario.mapping_db import load_mapping_db, save_mapping_db  # type: ignore
        from estagiario.gui_account_picker import AccountInlineSelector, bind_f2_open_picker  # type: ignore
        return (process_pdfs, MAPPING_XLSX, GEMINI_API_KEY, PDF_FOLDER,
                load_mapping_db, save_mapping_db, AccountInlineSelector, bind_f2_open_picker)
    except Exception:
        pass

    exe_dir = os.path.dirname(os.path.abspath(sys.argv[0] if getattr(sys, "frozen", False) else __file__))
    candidates = [exe_dir, os.getcwd()]
    if hasattr(sys, "_MEIPASS"):
        candidates.append(sys._MEIPASS)  # type: ignore

    for base in candidates:
        est_dir = os.path.join(base, "estagiario")
        if os.path.isdir(est_dir) and os.path.isfile(os.path.join(est_dir, "__init__.py")):
            if base not in sys.path: sys.path.insert(0, base)
            try:
                from estagiario.pipeline import process_pdfs  # type: ignore
                from estagiario.config import MAPPING_XLSX, GEMINI_API_KEY, PDF_FOLDER  # type: ignore
                from estagiario.mapping_db import load_mapping_db, save_mapping_db  # type: ignore
                from estagiario.gui_account_picker import AccountInlineSelector, bind_f2_open_picker  # type: ignore
                return (process_pdfs, MAPPING_XLSX, GEMINI_API_KEY, PDF_FOLDER,
                        load_mapping_db, save_mapping_db, AccountInlineSelector, bind_f2_open_picker)
            except Exception:
                pass

    for base in candidates:
        est_dir = os.path.join(base, "estagiario")
        if os.path.isdir(est_dir):
            return _load_estagiario_from_dir(est_dir)

    for base in candidates:
        needed = ["pipeline.py","config.py","mapping_db.py","gui_account_picker.py"]
        if all(os.path.isfile(os.path.join(base, f)) for f in needed):
            return _load_estagiario_from_dir(base)

    raise ModuleNotFoundError("Não encontrei 'estagiario' nem módulos soltos.")

try:
    (process_pdfs, MAPPING_XLSX, GEMINI_API_KEY, PDF_FOLDER,
     load_mapping_db, save_mapping_db, AccountInlineSelector, bind_f2_open_picker) = _resolve_and_import()
except Exception as e:
    root = tk.Tk(); root.withdraw()
    messagebox.showerror(
        "Importação de módulos",
        "Não encontrei os módulos do pacote 'estagiario'.\n\n"
        "Estrutura típica:\n"
        "  <pasta>/gui_tkinter.py\n"
        "  <pasta>/estagiario/  (com ou sem __init__.py)\n"
        "    pipeline.py, config.py, mapping_db.py, gui_account_picker.py, ...\n\n"
        f"Erro: {e}"
    )
    raise SystemExit(1)

# ===================== GUI =====================
def center_window(win, width=500, height=620):
    win.update_idletasks()
    sw = win.winfo_screenwidth()
    sh = win.winfo_screenheight()
    x = (sw // 2) - (width // 2)
    y = (sh // 2) - (height // 2)
    win.geometry(f"{width}x{height}+{x}+{y}")

root_app_window = None
dialog_queue = queue.Queue()
dialog_result = None

# ------------ Popup de Novo Mapeamento ------------
class NewMappingDialog(tk.Toplevel):
    def __init__(self, parent, empresa: str, desc: str, date_str: str, value_num: float):
        super().__init__(parent)
        self.title("Novo Mapeamento")
        self.transient(parent)
        self.grab_set()
        self.result = None
        self.empresa = empresa
        self._center(640, 280)

        main = ttk.Frame(self, padding=10)
        main.pack(fill="both", expand=True)

        ttk.Label(main, text=f"Descrição original:\n{desc}", justify=tk.LEFT).pack(anchor='w')
        ttk.Label(main, text=f"Data: {date_str}  •  Valor: R$ {value_num:.2f}", foreground='#555').pack(anchor='w', pady=(0,8))

        form = ttk.Frame(main); form.pack(fill="x", pady=(6,2))
        ttk.Label(form, text="Histórico:", width=14, anchor="e").grid(row=0, column=0, padx=5, pady=5, sticky="e")
        self.var_hist = tk.StringVar(); self.ent_hist = ttk.Entry(form, textvariable=self.var_hist, width=60)
        self.ent_hist.grid(row=0, column=1, padx=5, pady=5, sticky="ew")

        ttk.Label(form, text="Débito:", width=14, anchor="e").grid(row=1, column=0, padx=5, pady=5, sticky="e")
        self.var_deb = tk.StringVar(); self.ent_deb = ttk.Entry(form, textvariable=self.var_deb, width=24)
        self.ent_deb.grid(row=1, column=1, padx=5, pady=5, sticky="w")

        ttk.Label(form, text="Crédito:", width=14, anchor="e").grid(row=2, column=0, padx=5, pady=5, sticky="e")
        self.var_cred = tk.StringVar(); self.ent_cred = ttk.Entry(form, textvariable=self.var_cred, width=24)
        self.ent_cred.grid(row=2, column=1, padx=5, pady=5, sticky="w")

        form.grid_columnconfigure(1, weight=1)

        # controla último campo focado
        self._last_target_entry = self.ent_deb
        for w in (self.ent_deb, self.ent_cred, self.ent_hist):
            w.bind("<FocusIn>", lambda e, ww=w: setattr(self, "_last_target_entry", ww))

        def _get_focus_entry():
            return getattr(self, "_last_target_entry", self.ent_deb)

        selector = AccountInlineSelector(main, self.empresa, _get_focus_entry)
        selector.pack(fill="x", pady=(6,0))
        bind_f2_open_picker(self, self.empresa, _get_focus_entry)

        btns = ttk.Frame(main); btns.pack(fill="x", pady=(10,0))
        ttk.Button(btns, text="Cancelar", command=self.destroy).pack(side="right")
        ttk.Button(btns, text="Salvar", command=self._on_save).pack(side="right", padx=6)

        self.ent_hist.focus_set()

    def _center(self, w, h):
        self.update_idletasks()
        sw = self.winfo_screenwidth(); sh = self.winfo_screenheight()
        x = (sw // 2) - (w // 2); y = (sh // 2) - (h // 2)
        self.geometry(f"{w}x{h}+{x}+{y}")

    def _on_save(self):
        hist = self.var_hist.get().strip()
        deb  = self.var_deb.get().strip()
        cred = self.var_cred.get().strip()
        if not hist:
            messagebox.showwarning("Campo obrigatório", "Informe o Histórico.", parent=self); return
        self.result = (hist, deb, cred)
        self.destroy()

# ------------ Infra: diálogos em thread ------------
def request_dialog_from_thread(dialog_type, *args, **kwargs):
    global dialog_result
    dialog_result = "WAITING"
    dialog_queue.put((dialog_type, args, kwargs))
    while dialog_result == "WAITING":
        import time; time.sleep(0.1)
    return dialog_result

def ask_mapping_gui(desc: str, date_str: str, value_num: float):
    return request_dialog_from_thread("ask_mapping", desc, date_str, value_num)

def choose_mapping_gui(desc: str, date_str: str, value_num: float, candidates, df_map: pd.DataFrame):
    return request_dialog_from_thread("choose_mapping", desc, date_str, value_num, candidates, df_map)

# ------------ Thread Worker ------------
class ProcessingThread(threading.Thread):
    def __init__(self, target_func, args_tuple, ui_controls_to_disable, ui_controls_to_enable, log_cb, completion_cb):
        super().__init__()
        self.target_func = target_func
        self.args_tuple = args_tuple
        self.ui_controls_to_disable = ui_controls_to_disable
        self.ui_controls_to_enable = ui_controls_to_enable
        self.log_cb = log_cb
        self.completion_cb = completion_cb
        self._stop_event = threading.Event()
    def run(self):
        try:
            for c in self.ui_controls_to_disable:
                if c: c.config(state=tk.DISABLED)
            self.target_func(*self.args_tuple)
            if not self._stop_event.is_set():
                self.completion_cb(success=True, message="Processamento concluído com sucesso!")
        except Exception as e:
            import traceback
            self.log_cb(f"ERRO: {e}")
            self.log_cb(traceback.format_exc())
            if not self._stop_event.is_set():
                self.completion_cb(success=False, message=str(e))
        finally:
            for c in self.ui_controls_to_enable:
                if c: c.config(state=tk.NORMAL)
    def stop(self): self._stop_event.set()

# ------------ GUI Principal ------------
def main_gui():
    global root_app_window
    root_app_window = tk.Tk()
    root_app_window.title("Estagiário Contábil (Gemini)")

    try: style = ttk.Style(); style.theme_use('clam')
    except Exception: pass
    center_window(root_app_window)

    # fila de diálogos
    def check_dialog_queue():
        global dialog_result
        try:
            dialog_type, args, kwargs = dialog_queue.get_nowait()
            if dialog_type == "ask_mapping":
                desc, date_str, value_num = args
                empresa_atual = empresa_var.get() or ""
                dlg = NewMappingDialog(root_app_window, empresa_atual, desc, date_str, value_num)
                root_app_window.wait_window(dlg)
                dialog_result = dlg.result
            elif dialog_type == "choose_mapping":
                desc, date_str, value_num, candidates, df_map = args
                dialog_result = None
                if candidates:
                    dialog_result = candidates[0][0]
            dialog_queue.task_done()
        except queue.Empty: pass
        finally:
            root_app_window.after(100, check_dialog_queue)

    # --- Empresa ---
    empresa_frame = ttk.LabelFrame(root_app_window, text="1. Empresa / Base de Mapeamentos", padding=10)
    empresa_frame.pack(padx=10, pady=(10,5), fill=tk.X)
    ttk.Label(empresa_frame, text="Empresa Ativa:").grid(row=0, column=0, padx=5, pady=5, sticky=tk.W)

    try:
        available_sheet_names = pd.ExcelFile(MAPPING_XLSX).sheet_names if os.path.exists(MAPPING_XLSX) else []
    except Exception: available_sheet_names = []

    empresa_var = tk.StringVar()
    empresa_combobox = ttk.Combobox(empresa_frame, textvariable=empresa_var, values=available_sheet_names, state="readonly", width=38)
    empresa_combobox.grid(row=0, column=1, padx=5, pady=5, sticky=tk.EW)
    if available_sheet_names: empresa_combobox.current(0)
    empresa_frame.grid_columnconfigure(1, weight=1)

    # --- Botões principais ---
    actions_frame = ttk.LabelFrame(root_app_window, text="2. Entradas e Processamento", padding=10)
    actions_frame.pack(padx=10, pady=5, fill=tk.X)

    root_app_window.manual_entries_list = []
    selected_files_full_paths = []
    files_display_var = tk.StringVar(value="Nenhum arquivo selecionado.")

    def choose_files_to_process():
        nonlocal selected_files_full_paths
        initial_dir_files = PDF_FOLDER if (PDF_FOLDER and os.path.isdir(PDF_FOLDER)) else os.getcwd()
        chosen_files = filedialog.askopenfilenames(
            title="Selecione arquivos PDF/Excel", initialdir=initial_dir_files,
            filetypes=[("Documentos", "*.pdf *.xls *.xlsx"), ("Todos os Arquivos", "*.*")]
        )
        if chosen_files:
            selected_files_full_paths = [os.path.abspath(f) for f in chosen_files]
            files_display_var.set("\n".join([os.path.basename(f) for f in selected_files_full_paths]))
        else:
            selected_files_full_paths = []; files_display_var.set("Nenhum arquivo selecionado.")

    select_files_button = ttk.Button(actions_frame, text="Escolher Arquivos (PDF/Excel)", command=choose_files_to_process)
    select_files_button.pack(pady=5, fill=tk.X)
    ttk.Label(actions_frame, textvariable=files_display_var, wraplength=450, justify=tk.LEFT).pack(pady=(0,5))

    log_frame = ttk.LabelFrame(root_app_window, text="Log de Processamento", padding=10)
    log_frame.pack(padx=10, pady=5, fill=tk.BOTH, expand=True)
    log_text_area = tk.Text(log_frame, wrap="word", height=12, state=tk.DISABLED, bg="#f0f0f0")
    log_scroll = ttk.Scrollbar(log_frame, orient="vertical", command=log_text_area.yview)
    log_text_area.configure(yscrollcommand=log_scroll.set); log_scroll.pack(side=tk.RIGHT, fill=tk.Y)
    log_text_area.pack(fill=tk.BOTH, expand=True)

    def gui_log_callback(msg: str):
        log_text_area.config(state=tk.NORMAL)
        log_text_area.insert(tk.END, f"{pd.Timestamp.now().strftime('%H:%M:%S')} - {msg}\n")
        log_text_area.see(tk.END)
        log_text_area.config(state=tk.DISABLED)

    current_processing_thread = None
    def handle_processing_completion(success, message):
        nonlocal current_processing_thread
        gui_log_callback(message)
        current_processing_thread = None

    def start_processing_main():
        nonlocal current_processing_thread
        selected_empresa = empresa_var.get()
        if not selected_empresa: messagebox.showerror("Empresa", "Selecione uma empresa."); return
        if current_processing_thread and current_processing_thread.is_alive(): return
        output_csv_filename = ""
        args_for_pipeline = (selected_empresa, os.getcwd(), output_csv_filename,
                             False, gui_log_callback, ask_mapping_gui, choose_mapping_gui,
                             root_app_window.manual_entries_list, False, selected_files_full_paths)
        controls = [empresa_combobox, select_files_button, process_button]
        current_processing_thread = ProcessingThread(process_pdfs, args_for_pipeline, controls, controls, gui_log_callback, handle_processing_completion)
        current_processing_thread.start()

    process_button = ttk.Button(root_app_window, text="Iniciar Processamento", command=start_processing_main)
    process_button.pack(pady=(5,10), padx=10, fill=tk.X)

    root_app_window.after(100, check_dialog_queue)
    root_app_window.mainloop()

if __name__ == "__main__":
    main_gui()
