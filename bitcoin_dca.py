#!/usr/bin/env python3
"""
Bitcoin DCA Tracker
Met Box 3 Aanwasbelasting berekening (nieuwe wet, 36% over jaarlijkse aanwas)
"""

import tkinter as tk
from tkinter import ttk, messagebox
import sqlite3
import threading
from datetime import datetime, date

try:
    import requests
    REQUESTS_OK = True
except ImportError:
    REQUESTS_OK = False

# ── Kleuren (donker crypto-thema) ─────────────────────────────────────────────
BG_DARK    = '#0d1117'
BG_MEDIUM  = '#161b22'
BG_LIGHT   = '#21262d'
ORANGE     = '#f7931a'   # Bitcoin oranje
GREEN      = '#3fb950'
RED        = '#f85149'
TXT_MAIN   = '#e6edf3'
TXT_DIM    = '#8b949e'
BORDER     = '#30363d'

# ── Belastingconstanten ────────────────────────────────────────────────────────
TAX_RATE       = 0.36
TAX_FREE_EUR   = 1_800.0   # heffingsvrij inkomen Box 3


# ══════════════════════════════════════════════════════════════════════════════
# DATABASE
# ══════════════════════════════════════════════════════════════════════════════
class Database:
    def __init__(self, path='bitcoin_dca.db'):
        self.path = path
        with self._conn() as c:
            c.execute('''
                CREATE TABLE IF NOT EXISTS transactions (
                    id            INTEGER PRIMARY KEY AUTOINCREMENT,
                    date          TEXT    NOT NULL,
                    eur_amount    REAL    NOT NULL,
                    btc_amount    REAL    NOT NULL,
                    btc_price_eur REAL    NOT NULL,
                    notes         TEXT    DEFAULT ""
                )
            ''')

    def _conn(self):
        return sqlite3.connect(self.path)

    def add(self, date, eur, btc, price, notes=''):
        with self._conn() as c:
            c.execute(
                'INSERT INTO transactions (date,eur_amount,btc_amount,btc_price_eur,notes) '
                'VALUES (?,?,?,?,?)',
                (date, eur, btc, price, notes)
            )

    def delete(self, tx_id):
        with self._conn() as c:
            c.execute('DELETE FROM transactions WHERE id=?', (tx_id,))

    def all(self):
        with self._conn() as c:
            return c.execute(
                'SELECT id,date,eur_amount,btc_amount,btc_price_eur,notes '
                'FROM transactions ORDER BY date DESC, id DESC'
            ).fetchall()


# ══════════════════════════════════════════════════════════════════════════════
# PRIJSSERVICE  (CoinGecko – gratis, geen API-key nodig)
# ══════════════════════════════════════════════════════════════════════════════
def fetch_current_price():
    if not REQUESTS_OK:
        return None
    try:
        r = requests.get(
            'https://api.coingecko.com/api/v3/simple/price'
            '?ids=bitcoin&vs_currencies=eur',
            timeout=8
        )
        return float(r.json()['bitcoin']['eur'])
    except Exception:
        return None


def fetch_price_on_date(dd_mm_yyyy: str):
    """Historische BTC/EUR prijs via CoinGecko (formaat: DD-MM-YYYY)."""
    if not REQUESTS_OK:
        return None
    try:
        r = requests.get(
            f'https://api.coingecko.com/api/v3/coins/bitcoin/history'
            f'?date={dd_mm_yyyy}&localization=false',
            timeout=10
        )
        return float(r.json()['market_data']['current_price']['eur'])
    except Exception:
        return None


# ══════════════════════════════════════════════════════════════════════════════
# HULP-WIDGET: Aankoop-dialoog
# ══════════════════════════════════════════════════════════════════════════════
class AddDialog:
    def __init__(self, parent, current_price, on_save):
        self._on_save = on_save

        dlg = tk.Toplevel(parent)
        dlg.title('Aankoop Toevoegen')
        dlg.geometry('430x360')
        dlg.configure(bg=BG_MEDIUM)
        dlg.resizable(False, False)
        dlg.transient(parent)
        dlg.grab_set()

        # Centreren t.o.v. ouder-venster
        dlg.update_idletasks()
        x = parent.winfo_x() + (parent.winfo_width()  - 430) // 2
        y = parent.winfo_y() + (parent.winfo_height() - 360) // 2
        dlg.geometry(f'430x360+{x}+{y}')
        self._dlg = dlg

        tk.Label(dlg, text='Nieuwe Aankoop', font=('Segoe UI', 13, 'bold'),
                 bg=BG_MEDIUM, fg=TXT_MAIN).pack(anchor='w', padx=22, pady=(18, 12))

        form = tk.Frame(dlg, bg=BG_MEDIUM)
        form.pack(fill='x', padx=22)

        def entry_row(label, default=''):
            f = tk.Frame(form, bg=BG_MEDIUM)
            f.pack(fill='x', pady=4)
            tk.Label(f, text=label, font=('Segoe UI', 9), bg=BG_MEDIUM,
                     fg=TXT_DIM, width=22, anchor='w').pack(side='left')
            var = tk.StringVar(value=default)
            e = tk.Entry(f, textvariable=var, font=('Consolas', 10),
                         bg=BG_LIGHT, fg=TXT_MAIN, relief='flat',
                         insertbackground=TXT_MAIN, width=17)
            e.pack(side='left', ipady=5, padx=4)
            return var, e

        today = date.today().strftime('%Y-%m-%d')
        self.date_var,  _         = entry_row('Datum  (JJJJ-MM-DD):', today)
        self.eur_var,   _         = entry_row('Bedrag  (€):')
        self.price_var, _         = entry_row('BTC-prijs  (€):',
                                              f'{current_price:.0f}' if current_price else '')
        self.btc_var,   btc_entry = entry_row('BTC bedrag  (auto-berekend):')
        self.notes_var, _         = entry_row('Notities  (optioneel):')
        btc_entry.config(state='readonly')

        def recalc(*_):
            try:
                v = float(self.eur_var.get()) / float(self.price_var.get())
                self.btc_var.set(f'{v:.8f}')
            except Exception:
                self.btc_var.set('')

        self.eur_var.trace_add('write', recalc)
        self.price_var.trace_add('write', recalc)

        btns = tk.Frame(dlg, bg=BG_MEDIUM)
        btns.pack(pady=16)
        tk.Button(btns, text='Annuleren', font=('Segoe UI', 9),
                  bg=BG_LIGHT, fg=TXT_DIM, relief='flat',
                  cursor='hand2', padx=14, pady=7,
                  command=dlg.destroy).pack(side='left', padx=6)
        tk.Button(btns, text='Opslaan', font=('Segoe UI', 9, 'bold'),
                  bg=ORANGE, fg='white', relief='flat',
                  cursor='hand2', padx=14, pady=7,
                  command=self._save).pack(side='left', padx=6)

    def _save(self):
        try:
            d     = self.date_var.get().strip()
            eur   = float(self.eur_var.get().replace(',', '.'))
            price = float(self.price_var.get().replace(',', '.'))
            datetime.strptime(d, '%Y-%m-%d')
            if eur <= 0 or price <= 0:
                raise ValueError('Bedrag en prijs moeten groter dan 0 zijn.')
            btc   = eur / price
            notes = self.notes_var.get().strip()
            self._on_save(d, eur, btc, price, notes)
            self._dlg.destroy()
        except ValueError as e:
            messagebox.showerror('Invoerfout', str(e), parent=self._dlg)


# ══════════════════════════════════════════════════════════════════════════════
# HOOFDAPPLICATIE
# ══════════════════════════════════════════════════════════════════════════════
class App:
    REFRESH_MS = 5 * 60 * 1000   # prijs elke 5 minuten verversen

    def __init__(self, root: tk.Tk):
        self.root = root
        root.title('₿itcoin DCA Tracker  |  Box 3 Aanwasbelasting')
        root.geometry('1300x840')
        root.minsize(1050, 720)
        root.configure(bg=BG_DARK)

        self.db             = Database()
        self.current_price  = None
        self._fetching      = False

        self._styles()
        self._build()
        self._refresh()
        self._price_fetch()

    # ── Stijlen ──────────────────────────────────────────────────────────────
    def _styles(self):
        s = ttk.Style()
        s.theme_use('clam')
        s.configure('TV.Treeview',
                    background=BG_MEDIUM, foreground=TXT_MAIN,
                    fieldbackground=BG_MEDIUM, borderwidth=0,
                    rowheight=26, font=('Consolas', 9))
        s.configure('TV.Treeview.Heading',
                    background=BG_LIGHT, foreground=TXT_DIM,
                    borderwidth=0, font=('Segoe UI', 9, 'bold'))
        s.map('TV.Treeview',
              background=[('selected', '#264f78')],
              foreground=[('selected', TXT_MAIN)])
        s.configure('V.TScrollbar',
                    background=BG_LIGHT, troughcolor=BG_DARK,
                    borderwidth=0, arrowsize=11)

    # ── Lay-out opbouw ────────────────────────────────────────────────────────
    def _build(self):
        self.root.grid_rowconfigure(1, weight=1)
        self.root.grid_columnconfigure(0, weight=1)
        self._build_header()
        body = tk.Frame(self.root, bg=BG_DARK)
        body.grid(row=1, column=0, sticky='nsew', padx=12, pady=(0, 12))
        body.grid_rowconfigure(0, weight=1)
        body.grid_columnconfigure(0, weight=3)
        body.grid_columnconfigure(1, weight=2)
        self._build_left(body)
        self._build_right(body)

    # ── Header ────────────────────────────────────────────────────────────────
    def _build_header(self):
        hdr = tk.Frame(self.root, bg=BG_MEDIUM)
        hdr.grid(row=0, column=0, sticky='ew')
        hdr.grid_columnconfigure(1, weight=1)

        # Links: logo + titel
        left = tk.Frame(hdr, bg=BG_MEDIUM)
        left.grid(row=0, column=0, padx=18, pady=14)
        tk.Label(left, text='₿', font=('Segoe UI', 26, 'bold'),
                 bg=BG_MEDIUM, fg=ORANGE).pack(side='left', padx=(0, 8))
        t = tk.Frame(left, bg=BG_MEDIUM)
        t.pack(side='left')
        tk.Label(t, text='Bitcoin DCA Tracker',
                 font=('Segoe UI', 15, 'bold'), bg=BG_MEDIUM, fg=TXT_MAIN).pack(anchor='w')
        tk.Label(t, text='Box 3 Aanwasbelasting  –  36% over jaarlijkse aanwas  |  Heffingsvrij: € 1.800',
                 font=('Segoe UI', 7), bg=BG_MEDIUM, fg=TXT_DIM).pack(anchor='w')

        # Rechts: live prijs
        right = tk.Frame(hdr, bg=BG_MEDIUM)
        right.grid(row=0, column=2, padx=18, pady=14)
        tk.Label(right, text='BTC / EUR (live)',
                 font=('Segoe UI', 8), bg=BG_MEDIUM, fg=TXT_DIM).pack(anchor='e')
        self.lbl_price = tk.Label(right, text='—',
                                  font=('Consolas', 22, 'bold'), bg=BG_MEDIUM, fg=ORANGE)
        self.lbl_price.pack(anchor='e')
        self.lbl_price_time = tk.Label(right, text='',
                                       font=('Segoe UI', 7), bg=BG_MEDIUM, fg=TXT_DIM)
        self.lbl_price_time.pack(anchor='e')

        tk.Button(hdr, text='↻  Ververs prijs',
                  font=('Segoe UI', 8), bg=BG_LIGHT, fg=TXT_DIM,
                  relief='flat', cursor='hand2', padx=10, pady=5,
                  command=self._price_fetch
                  ).grid(row=0, column=3, padx=(0, 18))

    # ── Linker paneel (transacties) ────────────────────────────────────────────
    def _build_left(self, parent):
        panel = tk.Frame(parent, bg=BG_MEDIUM)
        panel.grid(row=0, column=0, sticky='nsew', padx=(0, 6))
        panel.grid_rowconfigure(1, weight=1)
        panel.grid_columnconfigure(0, weight=1)

        # Toolbar
        bar = tk.Frame(panel, bg=BG_MEDIUM)
        bar.grid(row=0, column=0, columnspan=2, sticky='ew', padx=14, pady=10)
        bar.grid_columnconfigure(0, weight=1)
        tk.Label(bar, text='Transacties', font=('Segoe UI', 11, 'bold'),
                 bg=BG_MEDIUM, fg=TXT_MAIN).grid(row=0, column=0, sticky='w')
        tk.Button(bar, text='＋  Aankoop toevoegen',
                  font=('Segoe UI', 9, 'bold'), bg=ORANGE, fg='white',
                  relief='flat', cursor='hand2', padx=12, pady=6,
                  command=self._add_tx).grid(row=0, column=1)

        # Tabel
        cols = ('date', 'eur', 'btc', 'buy_px', 'cur_val', 'pl', 'notes')
        self.tree = ttk.Treeview(panel, columns=cols, show='headings',
                                 style='TV.Treeview', selectmode='browse')
        col_cfg = [
            ('date',    'Datum',          95,  'center'),
            ('eur',     'Geïnvesteerd',  110,  'e'),
            ('btc',     'BTC',           125,  'e'),
            ('buy_px',  'Aankoopprijs',  115,  'e'),
            ('cur_val', 'Huidige waarde',120,  'e'),
            ('pl',      'Winst / Verlies',165, 'e'),
            ('notes',   'Notities',       130, 'w'),
        ]
        for cid, hd, w, anc in col_cfg:
            self.tree.heading(cid, text=hd)
            self.tree.column(cid, width=w, anchor=anc, stretch=(cid == 'notes'))

        self.tree.grid(row=1, column=0, sticky='nsew', padx=(14, 0), pady=(0, 4))
        sb = ttk.Scrollbar(panel, orient='vertical', command=self.tree.yview,
                           style='V.TScrollbar')
        sb.grid(row=1, column=1, sticky='ns', padx=(0, 5), pady=(0, 4))
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.tag_configure('profit', foreground=GREEN)
        self.tree.tag_configure('loss',   foreground=RED)

        # Voettekst
        foot = tk.Frame(panel, bg=BG_MEDIUM)
        foot.grid(row=2, column=0, columnspan=2, sticky='ew', padx=14, pady=(0, 10))
        tk.Button(foot, text='Verwijder geselecteerde',
                  font=('Segoe UI', 8), bg=BG_LIGHT, fg=RED,
                  relief='flat', cursor='hand2', padx=10, pady=5,
                  command=self._delete_tx).pack(side='left')
        self.lbl_status = tk.Label(foot, text='', font=('Segoe UI', 8),
                                   bg=BG_MEDIUM, fg=TXT_DIM)
        self.lbl_status.pack(side='right')

    # ── Rechter paneel (samenvatting + belasting) ─────────────────────────────
    def _build_right(self, parent):
        panel = tk.Frame(parent, bg=BG_DARK)
        panel.grid(row=0, column=1, sticky='nsew', padx=(6, 0))
        panel.grid_rowconfigure(1, weight=1)
        panel.grid_columnconfigure(0, weight=1)
        self._build_summary(panel)
        self._build_tax(panel)

    # ── Portfolio samenvatting ────────────────────────────────────────────────
    def _build_summary(self, parent):
        card = tk.Frame(parent, bg=BG_MEDIUM)
        card.grid(row=0, column=0, sticky='ew', pady=(0, 6))
        card.grid_columnconfigure(0, weight=1)
        card.grid_columnconfigure(1, weight=1)

        tk.Label(card, text='Portfolio Overzicht',
                 font=('Segoe UI', 11, 'bold'), bg=BG_MEDIUM, fg=TXT_MAIN
                 ).grid(row=0, column=0, columnspan=2, sticky='w', padx=14, pady=(12, 8))

        items = [
            ('total_btc',      'Totaal BTC',           1, 0),
            ('total_invested', 'Geïnvesteerd (€)',      1, 1),
            ('current_value',  'Huidige waarde (€)',    2, 0),
            ('total_pl',       'Winst / Verlies (€)',   2, 1),
            ('avg_price',      'Gem. aankoopprijs',     3, 0),
            ('pl_pct',         'Rendement',             3, 1),
            ('roi',            'ROI multiple',          4, 0),
            ('n_tx',           'Aantal aankopen',       4, 1),
        ]
        self.sum_lbl = {}
        for key, label, row, col in items:
            f = tk.Frame(card, bg=BG_LIGHT, padx=10, pady=8)
            f.grid(row=row, column=col, padx=4, pady=3, sticky='ew')
            tk.Label(f, text=label, font=('Segoe UI', 7),
                     bg=BG_LIGHT, fg=TXT_DIM).pack(anchor='w')
            lbl = tk.Label(f, text='—', font=('Consolas', 12, 'bold'),
                           bg=BG_LIGHT, fg=TXT_MAIN)
            lbl.pack(anchor='w')
            self.sum_lbl[key] = lbl

        tk.Frame(card, height=8, bg=BG_MEDIUM).grid(row=5, column=0)

    # ── Box 3 belasting ───────────────────────────────────────────────────────
    def _build_tax(self, parent):
        card = tk.Frame(parent, bg=BG_MEDIUM)
        card.grid(row=1, column=0, sticky='nsew')
        card.grid_columnconfigure(0, weight=1)

        tk.Label(card, text='Box 3  –  Aanwasbelasting',
                 font=('Segoe UI', 11, 'bold'), bg=BG_MEDIUM, fg=TXT_MAIN
                 ).grid(row=0, column=0, sticky='w', padx=14, pady=(12, 2))

        tk.Label(card,
                 text='Tarief: 36%  |  Heffingsvrij inkomen: € 1.800\n'
                      'Aanwas = eindwaarde − beginwaarde − nieuwe investeringen',
                 font=('Segoe UI', 7), bg=BG_MEDIUM, fg=TXT_DIM, justify='left'
                 ).grid(row=1, column=0, sticky='w', padx=14, pady=(0, 6))

        # Jaar-kiezer
        yr = tk.Frame(card, bg=BG_MEDIUM)
        yr.grid(row=2, column=0, sticky='w', padx=14, pady=2)
        tk.Label(yr, text='Belastingjaar:', font=('Segoe UI', 9),
                 bg=BG_MEDIUM, fg=TXT_DIM).pack(side='left')
        self.year_var = tk.IntVar(value=datetime.now().year)
        spin = tk.Spinbox(yr, from_=2019, to=datetime.now().year + 1,
                          textvariable=self.year_var, width=6,
                          font=('Consolas', 10), bg=BG_LIGHT, fg=TXT_MAIN,
                          buttonbackground=BG_LIGHT, relief='flat',
                          command=self._update_tax)
        spin.pack(side='left', padx=6)
        spin.bind('<Return>', lambda _e: self._update_tax())

        # Prijs-invoer
        pf = tk.Frame(card, bg=BG_MEDIUM)
        pf.grid(row=3, column=0, sticky='ew', padx=14, pady=4)

        def price_row(label, btn_lbl, btn_cmd):
            f = tk.Frame(pf, bg=BG_MEDIUM)
            f.pack(fill='x', pady=3)
            tk.Label(f, text=label, font=('Segoe UI', 8), bg=BG_MEDIUM,
                     fg=TXT_DIM, width=22, anchor='w').pack(side='left')
            var = tk.StringVar()
            tk.Entry(f, textvariable=var, font=('Consolas', 9),
                     bg=BG_LIGHT, fg=TXT_MAIN, relief='flat',
                     insertbackground=TXT_MAIN, width=12
                     ).pack(side='left', ipady=4, padx=4)
            var.trace_add('write', lambda *_: self._update_tax())
            tk.Button(f, text=btn_lbl, font=('Segoe UI', 7),
                      bg=BG_LIGHT, fg=ORANGE, relief='flat',
                      cursor='hand2', padx=6, command=btn_cmd).pack(side='left')
            return var

        self.var_jan1  = price_row('BTC-prijs 1 jan (€):',   'Ophalen',       self._fetch_jan1)
        self.var_dec31 = price_row('BTC-prijs 31 dec (€):',  'Gebruik huidig', self._use_current)

        # Scheidingslijn
        tk.Frame(card, bg=BORDER, height=1).grid(row=4, column=0, sticky='ew', padx=14, pady=6)

        # Resultaten
        res = tk.Frame(card, bg=BG_MEDIUM)
        res.grid(row=5, column=0, sticky='ew', padx=14)

        tax_rows = [
            ('btc_begin',    'BTC begin jaar',              False),
            ('btc_eind',     'BTC eind jaar',               False),
            ('val_begin',    'Waarde begin jaar',            False),
            ('val_eind',     'Waarde eind jaar',             False),
            ('investments',  'Investeringen dit jaar',       False),
            ('aanwas',       'Aanwas (belastbare winst)',    False),
            ('heffingsvrij', 'Heffingsvrij inkomen',         False),
            ('belastbaar',   'Belastbaar bedrag',            False),
            ('belasting',    'Te betalen belasting (36%)',   True),
        ]
        self.tax_lbl = {}
        for key, label, bold in tax_rows:
            row = tk.Frame(res, bg=BG_MEDIUM)
            row.pack(fill='x', pady=1)
            fg = ORANGE if bold else TXT_DIM
            fnt_l = ('Segoe UI', 8, 'bold') if bold else ('Segoe UI', 8)
            fnt_v = ('Consolas', 10, 'bold') if bold else ('Consolas', 9)
            tk.Label(row, text=label, font=fnt_l, bg=BG_MEDIUM,
                     fg=fg, width=28, anchor='w').pack(side='left')
            lbl = tk.Label(row, text='—', font=fnt_v, bg=BG_MEDIUM, fg=TXT_MAIN)
            lbl.pack(side='left', padx=4)
            self.tax_lbl[key] = lbl

        tk.Label(card,
                 text='⚠  Indicatieve berekening. Raadpleeg een belastingadviseur\n'
                      '    voor uw definitieve aangifte inkomstenbelasting.\n'
                      '    Andere Box 3 vermogensbestanddelen (spaargeld, overige\n'
                      '    beleggingen) beïnvloeden het heffingsvrij inkomen.',
                 font=('Segoe UI', 7), bg=BG_MEDIUM, fg=TXT_DIM, justify='left'
                 ).grid(row=6, column=0, sticky='w', padx=14, pady=(8, 12))

    # ══════════════════════════════════════════════════════════════════════════
    # LOGICA
    # ══════════════════════════════════════════════════════════════════════════

    def _refresh(self):
        self._load_tree()
        self._update_summary()
        self._update_tax()

    def _load_tree(self):
        for item in self.tree.get_children():
            self.tree.delete(item)

        txs = self.db.all()
        for tx_id, dt, eur, btc, price, notes in txs:
            if self.current_price:
                cur = btc * self.current_price
                pl  = cur - eur
                pct = pl / eur * 100 if eur else 0
                cur_s = f'€ {cur:,.2f}'
                pl_s  = f'{"+" if pl >= 0 else ""}€ {pl:,.2f}  ({pct:+.1f}%)'
                tag   = 'profit' if pl >= 0 else 'loss'
            else:
                cur_s = '—'
                pl_s  = '—'
                tag   = ''

            self.tree.insert('', 'end',
                             values=(dt,
                                     f'€ {eur:,.2f}',
                                     f'{btc:.8f}',
                                     f'€ {price:,.0f}',
                                     cur_s, pl_s,
                                     notes or '—'),
                             tags=(tag, f'id_{tx_id}'))

        n = len(txs)
        self.lbl_status.config(text=f'{n} transactie{"s" if n != 1 else ""}')

    def _update_summary(self):
        txs = self.db.all()
        if not txs:
            for lbl in self.sum_lbl.values():
                lbl.config(text='—', fg=TXT_MAIN)
            return

        total_btc = sum(t[3] for t in txs)
        total_eur = sum(t[2] for t in txs)
        avg_px    = total_eur / total_btc if total_btc else 0

        self.sum_lbl['total_btc'].config(text=f'{total_btc:.6f} BTC')
        self.sum_lbl['total_invested'].config(text=f'{total_eur:,.2f}')
        self.sum_lbl['avg_price'].config(text=f'€ {avg_px:,.0f}')
        self.sum_lbl['n_tx'].config(text=str(len(txs)))

        if self.current_price:
            cur  = total_btc * self.current_price
            pl   = cur - total_eur
            pct  = pl / total_eur * 100 if total_eur else 0
            roi  = cur / total_eur if total_eur else 1.0
            c    = GREEN if pl >= 0 else RED
            sign = '+' if pl >= 0 else ''

            self.sum_lbl['current_value'].config(text=f'{cur:,.2f}')
            self.sum_lbl['total_pl'].config(text=f'{sign}{pl:,.2f}', fg=c)
            self.sum_lbl['pl_pct'].config(text=f'{pct:+.2f}%', fg=c)
            self.sum_lbl['roi'].config(text=f'{roi:.2f}×', fg=c)
        else:
            for k in ('current_value', 'total_pl', 'pl_pct', 'roi'):
                self.sum_lbl[k].config(text='laden...', fg=TXT_DIM)

    def _update_tax(self, *_):
        try:
            year = int(self.year_var.get())
        except Exception:
            return

        sy   = str(year)
        txs  = self.db.all()

        txs_before = [t for t in txs if t[1][:4] < sy]
        txs_during = [t for t in txs if t[1][:4] == sy]
        txs_until  = txs_before + txs_during

        btc_begin   = sum(t[3] for t in txs_before)
        btc_eind    = sum(t[3] for t in txs_until)
        investments = sum(t[2] for t in txs_during)

        self.tax_lbl['btc_begin'].config(
            text=f'{btc_begin:.6f} BTC', fg=TXT_MAIN)
        self.tax_lbl['btc_eind'].config(
            text=f'{btc_eind:.6f} BTC', fg=TXT_MAIN)
        self.tax_lbl['investments'].config(
            text=f'€ {investments:,.2f}', fg=TXT_MAIN)

        try:
            p_jan = float(self.var_jan1.get().replace(',', '.').replace(' ', ''))
        except Exception:
            p_jan = None
        try:
            p_dec = float(self.var_dec31.get().replace(',', '.').replace(' ', ''))
        except Exception:
            p_dec = None

        if p_jan is not None and p_dec is not None:
            val_begin = btc_begin * p_jan
            val_eind  = btc_eind  * p_dec

            # Aanwas (waardestijging excl. nieuwe stortingen)
            aanwas      = val_eind - val_begin - investments
            belastbaar  = max(0.0, aanwas - TAX_FREE_EUR)
            belasting   = belastbaar * TAX_RATE

            self.tax_lbl['val_begin'].config(
                text=f'€ {val_begin:,.2f}', fg=TXT_MAIN)
            self.tax_lbl['val_eind'].config(
                text=f'€ {val_eind:,.2f}', fg=TXT_MAIN)
            self.tax_lbl['aanwas'].config(
                text=f'€ {aanwas:,.2f}',
                fg=GREEN if aanwas >= 0 else RED)
            self.tax_lbl['heffingsvrij'].config(
                text=f'€ {TAX_FREE_EUR:,.0f}', fg=TXT_MAIN)
            self.tax_lbl['belastbaar'].config(
                text=f'€ {belastbaar:,.2f}', fg=TXT_MAIN)
            self.tax_lbl['belasting'].config(
                text=f'€ {belasting:,.2f}',
                fg=RED if belasting > 0 else GREEN)
        else:
            for k in ('val_begin', 'val_eind', 'aanwas',
                      'heffingsvrij', 'belastbaar', 'belasting'):
                self.tax_lbl[k].config(text='vul prijzen in ↑', fg=TXT_DIM)

    # ── Transacties beheer ────────────────────────────────────────────────────
    def _add_tx(self):
        def save(d, eur, btc, price, notes):
            self.db.add(d, eur, btc, price, notes)
            self._refresh()
        AddDialog(self.root, self.current_price, save)

    def _delete_tx(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo('Info', 'Selecteer eerst een rij om te verwijderen.')
            return
        if not messagebox.askyesno('Bevestigen', 'Geselecteerde transactie verwijderen?'):
            return
        tags = self.tree.item(sel[0], 'tags')
        for tag in tags:
            if tag.startswith('id_'):
                self.db.delete(int(tag[3:]))
                self._refresh()
                return

    # ── Live prijs ────────────────────────────────────────────────────────────
    def _price_fetch(self):
        if self._fetching:
            return
        self._fetching = True
        self.lbl_price.config(text='laden...', fg=TXT_DIM)

        def worker():
            p = fetch_current_price()
            self.root.after(0, lambda: self._on_price(p))

        threading.Thread(target=worker, daemon=True).start()

    def _on_price(self, price):
        self._fetching = False
        if price:
            self.current_price = price
            self.lbl_price.config(text=f'€ {price:,.0f}', fg=ORANGE)
            self.lbl_price_time.config(
                text=f'bijgewerkt {datetime.now().strftime("%H:%M:%S")}')
            self._refresh()
        else:
            self.lbl_price.config(text='niet beschikbaar', fg=RED)
        # Volgende automatische verversing
        self.root.after(self.REFRESH_MS, self._price_fetch)

    # ── Historische prijs ophalen ─────────────────────────────────────────────
    def _fetch_jan1(self):
        year = self.year_var.get()

        def worker():
            p = fetch_price_on_date(f'01-01-{year}')
            if p:
                self.root.after(0, lambda: self.var_jan1.set(f'{p:.0f}'))
            else:
                self.root.after(0, lambda: messagebox.showwarning(
                    'Ophalen mislukt',
                    f'Prijs voor 1 januari {year} kon niet worden opgehaald.\n'
                    'Vul de prijs handmatig in (bijv. via CoinGecko.com).'
                ))

        threading.Thread(target=worker, daemon=True).start()

    def _use_current(self):
        if self.current_price:
            self.var_dec31.set(f'{self.current_price:.0f}')
        else:
            messagebox.showinfo('Info', 'Ververs eerst de live prijs.')


# ══════════════════════════════════════════════════════════════════════════════
# OPSTARTEN
# ══════════════════════════════════════════════════════════════════════════════
def main():
    root = tk.Tk()
    if not REQUESTS_OK:
        messagebox.showwarning(
            'Ontbrekende library',
            'De "requests" library ontbreekt.\n'
            'Installeer via:  pip install requests\n\n'
            'Live prijsgegevens zijn niet beschikbaar.\n'
            'U kunt wel handmatig transacties bijhouden.',
            parent=root
        )
    App(root)
    root.mainloop()


if __name__ == '__main__':
    main()
