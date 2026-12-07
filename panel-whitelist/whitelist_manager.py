#!/usr/bin/env python3
"""Gestor gráfico de Lista Blanca (Tkinter + pkexec) para Linux-liviano."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import sys
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from whitelist_core import (  # noqa: E402
    DEFAULT_ACCESS_LOG_PATH,
    DEFAULT_AUDIT_LOG_PATH,
    DEFAULT_DOMAINS_PATH,
    DEFAULT_SQUID_BIN,
    DEFAULT_SQUID_CONF_PATH,
    PRESETS,
    WhitelistError,
    apply_whitelist_atomically,
    deduplicate_and_prune,
    normalize_domain,
    parse_squid_denied_log,
    read_whitelist,
    test_domain_against_list,
)


class WhitelistManagerApp:
    def __init__(
        self,
        root: tk.Tk,
        domains_path: Path,
        squid_conf_path: Path,
        access_log_path: Path,
        audit_log_path: Path,
        squid_bin: str,
        demo_mode: bool = False,
    ) -> None:
        self.root = root
        self.domains_path = domains_path
        self.squid_conf_path = squid_conf_path
        self.access_log_path = access_log_path
        self.audit_log_path = audit_log_path
        self.squid_bin = squid_bin
        self.demo_mode = demo_mode

        self.entries: list[str] = []
        self.dirty = False

        self.root.title("Gestor de Lista Blanca — Internet Seguro")
        self.root.geometry("760x540")
        self.root.minsize(680, 460)

        self._build_ui()
        self.reload_from_disk()
        self.refresh_denied_logs()

    def _build_ui(self) -> None:
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        top = ttk.Frame(self.root, padding=(12, 10, 12, 6))
        top.pack(fill=tk.X)

        title_lbl = ttk.Label(
            top,
            text="Control de Acceso a Internet (Lista Blanca Squid)",
            font=("Sans", 12, "bold"),
        )
        title_lbl.pack(side=tk.LEFT)

        self.badge_var = tk.StringVar(value="0 dominios")
        ttk.Label(top, textvariable=self.badge_var, font=("Sans", 10, "bold")).pack(side=tk.RIGHT)

        if self.demo_mode:
            warn = ttk.Label(
                self.root,
                text="Modo solo lectura (ejecutado sin root/--demo): los cambios no se aplicarán al sistema.",
                foreground="#991b1b",
                padding=(12, 0, 12, 4),
            )
            warn.pack(fill=tk.X)

        self.notebook = ttk.Notebook(self.root, padding=(10, 4, 10, 4))
        self.notebook.pack(fill=tk.BOTH, expand=True)

        self.tab_allowed = ttk.Frame(self.notebook, padding=10)
        self.tab_denied = ttk.Frame(self.notebook, padding=10)
        self.tab_tools = ttk.Frame(self.notebook, padding=10)

        self.notebook.add(self.tab_allowed, text="1. Dominios permitidos")
        self.notebook.add(self.tab_denied, text="2. Bloqueados recientemente")
        self.notebook.add(self.tab_tools, text="3. Perfiles, Pruebas y Respaldo")

        self._build_allowed_tab()
        self._build_denied_tab()
        self._build_tools_tab()

        bottom = ttk.Frame(self.root, padding=(12, 6, 12, 10))
        bottom.pack(fill=tk.X)

        self.status_var = tk.StringVar(value="Listo.")
        ttk.Label(bottom, textvariable=self.status_var).pack(side=tk.LEFT)

        self.btn_apply = ttk.Button(
            bottom,
            text="Guardar y aplicar cambios",
            command=self.apply_changes,
        )
        self.btn_apply.pack(side=tk.RIGHT)

        ttk.Button(
            bottom,
            text="Recargar desde disco",
            command=self.reload_from_disk,
        ).pack(side=tk.RIGHT, padx=(0, 8))

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_allowed_tab(self) -> None:
        add_frame = ttk.LabelFrame(self.tab_allowed, text="Agregar dominio o URL", padding=8)
        add_frame.pack(fill=tk.X, pady=(0, 8))

        row1 = ttk.Frame(add_frame)
        row1.pack(fill=tk.X)

        self.domain_var = tk.StringVar()
        entry = ttk.Entry(row1, textvariable=self.domain_var)
        entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8))
        entry.bind("<Return>", lambda _e: self.add_domain_from_entry())

        ttk.Button(row1, text="Agregar", command=self.add_domain_from_entry).pack(side=tk.LEFT)

        self.subdomains_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(
            add_frame,
            text="Incluir subdominios (.dominio.com — recomendado para que carguen imágenes y CDN)",
            variable=self.subdomains_var,
        ).pack(anchor=tk.W, pady=(6, 0))

        search_frame = ttk.Frame(self.tab_allowed)
        search_frame.pack(fill=tk.X, pady=(0, 6))
        ttk.Label(search_frame, text="Buscar:").pack(side=tk.LEFT, padx=(0, 6))
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *_a: self._render_allowed_list())
        ttk.Entry(search_frame, textvariable=self.search_var).pack(
            side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8)
        )
        ttk.Button(
            search_frame,
            text="Eliminar seleccionados",
            command=self.remove_selected_domains,
        ).pack(side=tk.RIGHT)

        list_frame = ttk.Frame(self.tab_allowed)
        list_frame.pack(fill=tk.BOTH, expand=True)

        self.allowed_listbox = tk.Listbox(
            list_frame,
            selectmode=tk.EXTENDED,
            font=("Monospace", 10),
        )
        sb = ttk.Scrollbar(list_frame, orient=tk.VERTICAL, command=self.allowed_listbox.yview)
        self.allowed_listbox.configure(yscrollcommand=sb.set)
        self.allowed_listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb.pack(side=tk.RIGHT, fill=tk.Y)

    def _build_denied_tab(self) -> None:
        bar = ttk.Frame(self.tab_denied)
        bar.pack(fill=tk.X, pady=(0, 8))

        ttk.Label(bar, text="Filtrar:").pack(side=tk.LEFT, padx=(0, 6))
        self.denied_filter_var = tk.StringVar()
        self.denied_filter_var.trace_add("write", lambda *_a: self.refresh_denied_logs())
        ttk.Entry(bar, textvariable=self.denied_filter_var).pack(
            side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8)
        )

        ttk.Label(bar, text="Ventana:").pack(side=tk.LEFT, padx=(0, 4))
        self.denied_window_map: dict[str, int | None] = {
            "Todo": None,
            "Últimos 30 seg": 30,
            "Últimos 5 min": 300,
            "Última hora": 3600,
        }
        self.denied_window_var = tk.StringVar(value="Todo")
        win_combo = ttk.Combobox(
            bar,
            textvariable=self.denied_window_var,
            values=list(self.denied_window_map.keys()),
            state="readonly",
            width=15,
        )
        win_combo.pack(side=tk.LEFT, padx=(0, 8))
        win_combo.bind("<<ComboboxSelected>>", lambda _e: self.refresh_denied_logs())

        ttk.Button(bar, text="Actualizar registro", command=self.refresh_denied_logs).pack(
            side=tk.RIGHT
        )

        cols = ("domain", "count", "method", "last_seen")
        tree_frame = ttk.Frame(self.tab_denied)
        tree_frame.pack(fill=tk.BOTH, expand=True)

        self.denied_tree = ttk.Treeview(tree_frame, columns=cols, show="headings", selectmode="extended")
        self.denied_tree.heading("domain", text="Dominio bloqueado")
        self.denied_tree.heading("count", text="Intentos")
        self.denied_tree.heading("method", text="Método")
        self.denied_tree.heading("last_seen", text="Último intento")
        self.denied_tree.column("domain", width=310, anchor=tk.W)
        self.denied_tree.column("count", width=80, anchor=tk.CENTER)
        self.denied_tree.column("method", width=90, anchor=tk.CENTER)
        self.denied_tree.column("last_seen", width=160, anchor=tk.CENTER)

        sb = ttk.Scrollbar(tree_frame, orient=tk.VERTICAL, command=self.denied_tree.yview)
        self.denied_tree.configure(yscrollcommand=sb.set)
        self.denied_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb.pack(side=tk.RIGHT, fill=tk.Y)

        actions = ttk.Frame(self.tab_denied)
        actions.pack(fill=tk.X, pady=(8, 0))
        ttk.Button(
            actions,
            text="Permitir (.dominio + subdominios) y aplicar",
            command=lambda: self.allow_selected_denied(include_subdomains=True),
        ).pack(side=tk.LEFT, padx=(0, 8))
        ttk.Button(
            actions,
            text="Permitir solo dominio exacto y aplicar",
            command=lambda: self.allow_selected_denied(include_subdomains=False),
        ).pack(side=tk.LEFT)

    def _build_tools_tab(self) -> None:
        presets_box = ttk.LabelFrame(
            self.tab_tools,
            text="Perfiles rápidos (agrega dominio principal + CDNs necesarios)",
            padding=8,
        )
        presets_box.pack(fill=tk.X, pady=(0, 10))

        grid = ttk.Frame(presets_box)
        grid.pack(fill=tk.X)
        col = 0
        row = 0
        for key, info in PRESETS.items():
            btn = ttk.Button(
                grid,
                text=str(info["label"]),
                command=lambda k=key: self.add_preset(k),
            )
            btn.grid(row=row, column=col, sticky="ew", padx=4, pady=4)
            col += 1
            if col >= 3:
                col = 0
                row += 1
        for c in range(3):
            grid.columnconfigure(c, weight=1)

        test_box = ttk.LabelFrame(
            self.tab_tools,
            text="Comprobar si un sitio o URL está permitido",
            padding=8,
        )
        test_box.pack(fill=tk.X, pady=(0, 10))

        test_row = ttk.Frame(test_box)
        test_row.pack(fill=tk.X)
        self.test_url_var = tk.StringVar()
        test_entry = ttk.Entry(test_row, textvariable=self.test_url_var)
        test_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8))
        test_entry.bind("<Return>", lambda _e: self.run_domain_test())
        ttk.Button(test_row, text="Probar", command=self.run_domain_test).pack(side=tk.LEFT)

        self.test_result_var = tk.StringVar(value="Ingresá una URL o dominio para verificar coincidencia.")
        ttk.Label(test_box, textvariable=self.test_result_var).pack(anchor=tk.W, pady=(6, 0))

        io_box = ttk.LabelFrame(self.tab_tools, text="Respaldo y auditoría", padding=8)
        io_box.pack(fill=tk.X)

        ttk.Button(io_box, text="Exportar lista (.txt)", command=self.export_list).pack(
            side=tk.LEFT, padx=(0, 8)
        )
        ttk.Button(io_box, text="Importar lista (.txt)", command=self.import_list).pack(
            side=tk.LEFT, padx=(0, 8)
        )
        ttk.Button(io_box, text="Ver registro de cambios", command=self.show_audit_log).pack(
            side=tk.LEFT
        )

    def _set_dirty(self, dirty: bool, note: str = "") -> None:
        self.dirty = dirty
        if dirty:
            self.status_var.set(note or "Cambios pendientes: presioná 'Guardar y aplicar cambios'.")
        else:
            self.status_var.set(note or "Lista sincronizada con Squid.")

    def _render_allowed_list(self) -> None:
        query = self.search_var.get().strip().lower()
        self.allowed_listbox.delete(0, tk.END)
        for item in self.entries:
            if not query or query in item:
                self.allowed_listbox.insert(tk.END, item)
        self.badge_var.set(f"{len(self.entries)} dominios")

    def reload_from_disk(self) -> None:
        self.entries = read_whitelist(self.domains_path)
        self._render_allowed_list()
        self._set_dirty(False, f"Cargados {len(self.entries)} dominios desde {self.domains_path}.")

    def add_domain_from_entry(self) -> None:
        raw = self.domain_var.get()
        try:
            normalized = normalize_domain(raw, include_subdomains=self.subdomains_var.get())
        except ValueError as exc:
            messagebox.showwarning("Dominio inválido", str(exc), parent=self.root)
            return

        if normalized in self.entries:
            messagebox.showinfo("Ya existe", f"'{normalized}' ya está en la lista.", parent=self.root)
            return

        cleaned, pruned = deduplicate_and_prune(self.entries + [normalized])
        self.entries = cleaned
        self.domain_var.set("")
        self._render_allowed_list()
        extra = f" (simplificados: {', '.join(pruned)})" if pruned else ""
        self._set_dirty(True, f"Agregado '{normalized}'{extra}. Pendiente de aplicar.")

    def remove_selected_domains(self) -> None:
        sel = self.allowed_listbox.curselection()
        if not sel:
            return
        to_remove = {self.allowed_listbox.get(idx) for idx in sel}
        self.entries = [item for item in self.entries if item not in to_remove]
        self._render_allowed_list()
        self._set_dirty(True, f"Eliminados {len(to_remove)} dominio(s). Pendiente de aplicar.")

    def refresh_denied_logs(self) -> None:
        for row_id in self.denied_tree.get_children():
            self.denied_tree.delete(row_id)

        needle = self.denied_filter_var.get().strip().lower()
        since_sec = self.denied_window_map.get(self.denied_window_var.get())
        entries = parse_squid_denied_log(self.access_log_path, since_seconds=since_sec)
        for item in entries:
            if needle and needle not in item.domain:
                continue
            self.denied_tree.insert(
                "",
                tk.END,
                values=(item.domain, item.count, item.last_method, item.last_seen),
            )

    def allow_selected_denied(self, include_subdomains: bool) -> None:
        selected = self.denied_tree.selection()
        if not selected:
            messagebox.showinfo(
                "Sin selección",
                "Seleccioná al menos un dominio bloqueado de la tabla.",
                parent=self.root,
            )
            return

        added: list[str] = []
        for item_id in selected:
            vals = self.denied_tree.item(item_id, "values")
            if not vals:
                continue
            dom = str(vals[0])
            try:
                norm = normalize_domain(dom, include_subdomains=include_subdomains)
            except ValueError:
                continue
            if norm not in self.entries:
                self.entries.append(norm)
                added.append(norm)

        if not added:
            messagebox.showinfo("Sin cambios", "Los dominios seleccionados ya estaban permitidos.", parent=self.root)
            return

        self.entries, _ = deduplicate_and_prune(self.entries)
        self._render_allowed_list()
        self._set_dirty(True)
        self.apply_changes(summary=f"Aprobación rápida desde bloqueados: {', '.join(added)}")

    def add_preset(self, key: str) -> None:
        info = PRESETS[key]
        domains = list(info["domains"])  # type: ignore[arg-type]
        cleaned, pruned = deduplicate_and_prune(self.entries + domains)
        self.entries = cleaned
        self._render_allowed_list()
        self._set_dirty(
            True,
            f"Perfil '{info['label']}' agregado ({len(domains)} reglas). Presioná 'Guardar y aplicar cambios'.",
        )
        if pruned:
            messagebox.showinfo(
                "Reglas simplificadas",
                "Se consolidaron subdominios redundantes cubiertos por comodines:\n" + "\n".join(pruned),
                parent=self.root,
            )

    def run_domain_test(self) -> None:
        raw = self.test_url_var.get()
        try:
            allowed, rule = test_domain_against_list(raw, self.entries)
        except ValueError as exc:
            self.test_result_var.set(f"Entrada inválida: {exc}")
            return

        if allowed:
            self.test_result_var.set(f"PERMITIDO — coincide con la regla: {rule}")
        else:
            self.test_result_var.set("BLOQUEADO — no coincide con ninguna regla de la lista.")

    def export_list(self) -> None:
        target = filedialog.asksaveasfilename(
            parent=self.root,
            title="Exportar lista blanca",
            defaultextension=".txt",
            initialfile="whitelist-backup.txt",
            filetypes=[("Archivos de texto", "*.txt"), ("Todos", "*.*")],
        )
        if not target:
            return
        Path(target).write_text("\n".join(self.entries) + "\n", encoding="utf-8")
        messagebox.showinfo("Exportado", f"Lista guardada en:\n{target}", parent=self.root)

    def import_list(self) -> None:
        src = filedialog.askopenfilename(
            parent=self.root,
            title="Importar lista blanca",
            filetypes=[("Archivos de texto", "*.txt"), ("Todos", "*.*")],
        )
        if not src:
            return
        imported: list[str] = []
        invalid: list[str] = []
        for line in Path(src).read_text(encoding="utf-8", errors="replace").splitlines():
            clean = line.split("#", 1)[0].strip()
            if not clean:
                continue
            try:
                imported.append(normalize_domain(clean, include_subdomains=clean.startswith(".")))
            except ValueError:
                invalid.append(clean)

        self.entries, _ = deduplicate_and_prune(self.entries + imported)
        self._render_allowed_list()
        self._set_dirty(True, f"Importados {len(imported)} dominios válidos. Pendiente de aplicar.")
        if invalid:
            messagebox.showwarning(
                "Líneas omitidas",
                f"Se omitieron {len(invalid)} líneas inválidas:\n" + "\n".join(invalid[:10]),
                parent=self.root,
            )

    def show_audit_log(self) -> None:
        win = tk.Toplevel(self.root)
        win.title("Registro de cambios de Lista Blanca")
        win.geometry("620x360")
        txt = tk.Text(win, wrap=tk.WORD, font=("Monospace", 9))
        txt.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        if self.audit_log_path.exists():
            content = self.audit_log_path.read_text(encoding="utf-8", errors="replace")
            txt.insert("1.0", content or "(Sin registros aún)")
        else:
            txt.insert("1.0", f"(No existe {self.audit_log_path} aún)")
        txt.configure(state=tk.DISABLED)

    def apply_changes(self, summary: str = "Actualización desde Gestor Gráfico") -> None:
        if self.demo_mode:
            messagebox.showinfo(
                "Modo demo",
                "Modo solo lectura activo: no se escribió en /etc/whitelist ni se recargó Squid.",
                parent=self.root,
            )
            return

        if os.geteuid() != 0:
            messagebox.showerror(
                "Permisos insuficientes",
                "Ejecutá el Gestor mediante pkexec (menú Inicio) para aplicar cambios como root.",
                parent=self.root,
            )
            return

        try:
            res = apply_whitelist_atomically(
                self.entries,
                domains_path=self.domains_path,
                squid_conf_path=self.squid_conf_path,
                squid_bin=self.squid_bin,
                audit_log_path=self.audit_log_path,
                action_summary=summary,
            )
        except WhitelistError as exc:
            messagebox.showerror("Error al aplicar cambios", str(exc), parent=self.root)
            return

        self.entries = list(res["entries"])  # type: ignore[arg-type]
        self._render_allowed_list()
        self._set_dirty(False, "Cambios validados con Squid y aplicados correctamente.")
        messagebox.showinfo(
            "Aplicado",
            f"Lista blanca actualizada ({len(self.entries)} dominios activos) y Squid recargado.",
            parent=self.root,
        )

    def _on_close(self) -> None:
        if self.dirty:
            if not messagebox.askyesno(
                "Cambios sin guardar",
                "Tenés cambios sin aplicar en Squid. ¿Salir de todos modos?",
                parent=self.root,
            ):
                return
        self.root.destroy()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Gestor gráfico de Lista Blanca Squid.")
    parser.add_argument("--domains", type=Path, default=DEFAULT_DOMAINS_PATH)
    parser.add_argument("--squid-conf", type=Path, default=DEFAULT_SQUID_CONF_PATH)
    parser.add_argument("--access-log", type=Path, default=DEFAULT_ACCESS_LOG_PATH)
    parser.add_argument("--audit-log", type=Path, default=DEFAULT_AUDIT_LOG_PATH)
    parser.add_argument("--squid-bin", default=DEFAULT_SQUID_BIN)
    parser.add_argument("--demo", action="store_true", help="Modo de prueba en solo lectura")
    args = parser.parse_args(argv)

    demo_mode = args.demo or (os.geteuid() != 0)

    root = tk.Tk()
    if os.geteuid() != 0 and not args.demo:
        messagebox.showwarning(
            "Requiere administrador",
            "El Gestor se abrió sin permisos de administrador.\n"
            "Abrilo desde el menú Inicio (pkexec) para poder guardar cambios.",
            parent=root,
        )

    WhitelistManagerApp(
        root=root,
        domains_path=args.domains,
        squid_conf_path=args.squid_conf,
        access_log_path=args.access_log,
        audit_log_path=args.audit_log,
        squid_bin=args.squid_bin,
        demo_mode=demo_mode,
    )
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
