"""Offline component notebook. Start with: python app.py"""
import sys
import sqlite3
import json
import threading
import time
import csv
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk
from pathlib import Path
from urllib import error, parse, request
import socket
import logging
import io
import shutil
import re
try:
    from PIL import Image, ImageTk
except ImportError:
    Image = ImageTk = None

# Inside an .exe, keep data beside the .exe rather than in a temporary folder
APP_FILE = Path(sys.executable if getattr(sys, "frozen", False) else __file__)
DB_FILE = APP_FILE.with_name("components.db")
SETTINGS_FILE = APP_FILE.with_name("settings.json")
JLC_CATEGORY_CACHE_FILE = APP_FILE.with_name("jlc_categories_cache.json")
LOG_FILE = APP_FILE.with_name("app.log")
logging.basicConfig(
    filename=LOG_FILE,
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    encoding="utf-8",
)
LOGGER = logging.getLogger("salvaged_component_notebook")
CATEGORIES = [
    "resistor", "electrolytic capacitor", "ceramic capacitor", "film capacitor",
    "diode", "Zener", "transistor", "MOSFET", "IC", "optocoupler", "inductor",
    "transformer", "fuse", "thermistor", "varistor", "fan", "connector", "other",
    "battery", "potentiometer", "breadboard", "relay", "switch", "button", "LED",
    "lamp", "motor", "speaker", "microphone", "crystal/oscillator", "voltage regulator",
    "sensor", "display", "PCB/module", "cable/wire", "heatsink", "antenna", "socket",
    "buzzer", "power supply", "battery holder", "terminal block", "miscellaneous",
]
GUIDES = {
    "resistor": "Usually a small cylinder with coloured bands, or a flat SMD chip. Bands encode resistance and tolerance.",
    "electrolytic capacitor": "Often a can-shaped part with a stripe marking the negative lead. Check polarity and voltage marking.",
    "ceramic capacitor": "Usually a small disc or tan SMD block; often marked with a 3-digit capacitance code.",
    "film capacitor": "Usually a rectangular plastic package with capacitance and voltage printed on it.",
    "diode": "Often a small cylinder with a band marking the cathode; SMD types have printed codes.",
    "Zener": "A diode-like part; appearance alone rarely identifies its Zener voltage. Read its full marking.",
    "transistor": "Usually a three-lead package. Record the exact part marking; pinouts vary.",
    "MOSFET": "Usually a three-lead package. Record the full marking; gate, drain and source vary by part.",
    "IC": "Black package with multiple pins. Note the complete top marking and pin-1 dot/notch.",
    "optocoupler": "Usually a small multi-pin IC, often with a pin-1 notch or dot; may have an isolation gap inside.",
    "inductor": "Coil or ferrite component, sometimes a shielded SMD block. Markings may be hard to decode.",
    "transformer": "Wound component with multiple leads; note labels and any printed part number.",
    "fuse": "Glass/ceramic tube or small SMD link. Current and speed rating matter; inspect printed markings.",
    "thermistor": "Temperature-sensitive bead, disc or SMD part. Its appearance does not reveal its rating.",
    "varistor": "Often a disc with printed markings, commonly across a supply. Record its complete code.",
    "fan": "Motorized fan assembly. Record label voltage, current and model.",
    "connector": "Identify by shape, pitch, keying and pin count; record a photo and where it came from.",
    "other": "Record visible markings and take a photo to help identify it later.",
}
TEST_GUIDES = {
    "resistor": ("Set meter to resistance (Ω), suitable range. Power must be off; isolate one lead if possible.", "Probe across the two leads. A reading near the marked resistance is expected; open/OL or near 0 Ω can mean a fault, but circuit paths affect readings."),
    "electrolytic capacitor": ("SAFETY: discharge the capacitor first and verify near 0 V. Set meter to capacitance if available; otherwise resistance mode only for a rough check.", "Use capacitance mode across the leads with correct polarity. Compare with the printed value and tolerance. Resistance mode may rise while charging; this alone does not prove the capacitor is good."),
    "ceramic capacitor": ("SAFETY: discharge first and verify near 0 V. Set meter to capacitance if available.", "Probe across the leads. Compare capacitance with the code/value if the meter can measure it. In-circuit readings can be misleading."),
    "film capacitor": ("SAFETY: discharge first and verify near 0 V. Set meter to capacitance if available.", "Probe across the leads. Compare capacitance with the printed value and tolerance. Do not apply voltage for this basic check."),
    "diode": ("Power off and isolate one lead if possible. Set meter to diode-test mode.", "Red probe to anode and black to cathode: many silicon diodes show about 0.5–0.8 V. Reverse probes: usually OL. Schottky/LED types differ."),
    "Zener": ("Power off and isolate one lead. Set meter to diode-test mode. A basic multimeter cannot verify the Zener breakdown voltage.", "Check forward direction like an ordinary diode (often about 0.5–0.8 V for silicon) and reverse direction (usually OL). This does not confirm its Zener rating."),
    "transistor": ("Power off and remove/isolate the part. Set meter to diode-test mode. Identify the exact pinout first.", "A bipolar transistor has two base junctions that often behave like diodes. Pinout and device type vary; do not infer a pass from an unknown pinout."),
    "MOSFET": ("Power off; remove/isolate the part and discharge the gate safely. Use diode-test mode only after identifying exact pins and device type.", "Body-diode checks can help detect a short, but results depend on MOSFET type and meter. Avoid gate tests if pinout is uncertain."),
    "IC": ("Power off and remove/isolate the IC. Use resistance or diode mode only with a known pinout and reference data.", "There is no general multimeter pass reading for an unknown IC. Compare with a known-good part or datasheet."),
    "optocoupler": ("Power off and identify the LED input pins from the part datasheet. Set meter to diode-test mode.", "The input LED may show a diode drop in forward direction and OL reversed. This does not verify the output or isolation performance."),
    "inductor": ("Power off and isolate one lead if possible. Set meter to resistance (Ω) or continuity.", "A winding often has low finite resistance and should not be open. A shorted turn may not be detectable with a basic meter."),
    "transformer": ("Disconnect from all power and isolate the winding. Set meter to resistance (Ω).", "Check each winding for continuity and compare with known winding data. Do not test insulation or apply mains voltage with a basic meter."),
    "fuse": ("Remove the fuse from the circuit. Set meter to continuity or low resistance.", "A good fuse usually reads near 0 Ω/beeps. OL means open/blown. Replace only with the same rated type."),
    "thermistor": ("Disconnect from power and isolate one lead. Set meter to resistance (Ω). Let it reach room temperature.", "Compare resistance at a known temperature with its datasheet. Without its type and rating, a single resistance reading cannot determine health."),
    "varistor": ("Disconnect from power and isolate one lead. Set meter to high resistance (Ω).", "A healthy unpowered varistor often reads very high resistance. A low resistance suggests damage; a basic meter cannot verify clamp voltage."),
    "fan": ("Disconnect from power. Check the label first. Set meter to resistance/continuity across the motor leads only if the wiring is known.", "There is no universal winding reading. Do not spin-test by applying unknown voltage; compare with model data."),
    "connector": ("Disconnect from all power. Set meter to continuity or low resistance.", "Check continuity from each contact to its matching end and check adjacent contacts for unintended shorts. Pinout and circuit paths matter."),
    "other": ("Disconnect from all power. Identify the part and its pins before choosing a meter mode. Discharge capacitors first.", "No safe universal pass reading exists for an unidentified part. Record the measured value and check a datasheet or known-good sample."),
}

FIELDS = [
    ("name", "Name"), ("value", "Value"), ("unit", "Unit"),
    ("voltage_rating", "Voltage rating"), ("current_rating", "Current rating"),
    ("marking", "Writing on part"), ("pinout", "Pinout"),
    ("datasheet", "Datasheet link or PDF path"), ("quantity", "Quantity"),
    ("package", "Package / footprint"), ("lcsc_part_number", "LCSC part number"),
    ("stock", "Listed stock"), ("unit_price", "Online price (USD)"),
    ("manufacturer", "Manufacturer"), ("location", "Storage location"), ("photo", "Photo path"),
    ("reading", "Test reading"), ("notes", "Notes"),
]

COMPONENT_COLUMNS = [
    "name", "category", "value", "unit", "voltage_rating", "current_rating",
    "marking", "pinout", "datasheet", "quantity", "package", "lcsc_part_number",
    "stock", "unit_price", "location", "photo", "test_result", "reading", "notes", "manufacturer",
]
COMPONENT_INDEX = {key: index + 1 for index, key in enumerate(COMPONENT_COLUMNS)}


def connect_db():
    db = sqlite3.connect(DB_FILE)
    db.execute("""CREATE TABLE IF NOT EXISTS components (
        id INTEGER PRIMARY KEY, name TEXT, category TEXT NOT NULL, value TEXT, unit TEXT,
        voltage_rating TEXT, current_rating TEXT, marking TEXT, pinout TEXT, datasheet TEXT,
        quantity INTEGER DEFAULT 1, location TEXT, photo TEXT, test_result TEXT DEFAULT 'Not tested',
        reading TEXT, notes TEXT)""")
    existing_columns = {row[1] for row in db.execute("PRAGMA table_info(components)")}
    for column in ("package", "lcsc_part_number", "stock", "unit_price", "manufacturer"):
        if column not in existing_columns:
            db.execute(f"ALTER TABLE components ADD COLUMN {column} TEXT")
    db.execute("CREATE TABLE IF NOT EXISTS lookup_cache (query TEXT PRIMARY KEY, results_json TEXT NOT NULL, saved_at TEXT DEFAULT CURRENT_TIMESTAMP)")
    db.execute("""CREATE TABLE IF NOT EXISTS notes (
        id INTEGER PRIMARY KEY, component_id INTEGER, title TEXT NOT NULL, category TEXT,
        content TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY(component_id) REFERENCES components(id) ON DELETE SET NULL)""")
    db.commit()
    return db


def format_lcsc_number(value):
    code = str(value or "").strip()
    if not code:
        return ""
    return code.upper() if code[:1].casefold() == "c" else f"C{code}"


def rounded_image(root, fill, edge, size=24, radius=9):
    """Small rounded rectangle that ttk stretches into a button."""
    image = tk.PhotoImage(master=root, width=size, height=size)
    for y in range(size):
        for x in range(size):
            dx = max(radius - x - 0.5, x + 0.5 - (size - radius), 0)
            dy = max(radius - y - 0.5, y + 0.5 - (size - radius), 0)
            distance = (dx * dx + dy * dy) ** 0.5
            inner = min(x, y, size - 1 - x, size - 1 - y)
            if distance <= radius:
                on_edge = distance > radius - 1.2 or (not (dx and dy) and inner == 0)
                image.put(edge if on_edge else fill, to=(x, y, x + 1, y + 1))
    return image


def apply_theme(root):
    """Colours and widget styles from the Notebook UI kit."""
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass
    navy, text, border, blue = "#0B2C5B", "#14294B", "#C8D8F2", "#1769E8"
    body = ("Segoe UI", 10)
    bold = ("Segoe UI", 10, "bold")
    root.configure(background="#F3F7FF")
    style.configure(".", font=body, foreground=text, background="#FFFFFF", bordercolor=border, lightcolor=border, darkcolor=border)
    style.configure("TFrame", background="#FFFFFF")
    style.configure("Page.TFrame", background="#F3F7FF")
    style.configure("TLabel", background="#FFFFFF", foreground=text)
    root.button_images = []
    for name, fill, hover, ink in (("TButton", "#FFFFFF", "#EAF2FF", text), ("Primary.TButton", blue, "#1258BE", "#FFFFFF"),
                                   ("Success.TButton", "#16A36A", "#11855A", "#FFFFFF"), ("Danger.TButton", "#C65353", "#A94141", "#FFFFFF"),
                                   ("Secondary.TButton", "#6781A6", "#556C8E", "#FFFFFF")):
        edge = border if name == "TButton" else fill
        normal, active = rounded_image(root, fill, edge), rounded_image(root, hover, edge if name == "TButton" else hover)
        root.button_images += [normal, active]
        element = name.replace(".", "_") + ".round"
        style.element_create(element, "image", normal, ("pressed", active), ("active", active), border=10, sticky="nsew")
        style.layout(name, [(element, {"sticky": "nsew", "children": [("Button.padding", {"sticky": "nsew", "children": [("Button.label", {"sticky": "nsew"})]})]})])
        style.configure(name, padding=(14, 7), font=bold, background="#FFFFFF", foreground=ink, anchor="center")
        style.map(name, foreground=[("disabled", "#9AA8BD")])
    for name in ("TEntry", "TCombobox"):
        style.configure(name, fieldbackground="#FCFDFF", padding=5, arrowcolor=navy)
        style.map(name, bordercolor=[("focus", blue)], lightcolor=[("focus", blue)])
    style.map("TCombobox", fieldbackground=[("readonly", "#FCFDFF")])
    style.configure("TNotebook", background="#F3F7FF", borderwidth=0)
    style.configure("TNotebook.Tab", padding=(18, 6), font=bold, background="#DFEAFC")
    style.map("TNotebook.Tab", background=[("selected", blue)], foreground=[("selected", "#FFFFFF")])
    style.configure("Treeview", rowheight=32, background="#FFFFFF", fieldbackground="#FFFFFF", foreground=text)
    style.configure("Treeview.Heading", font=bold, background="#DCE9FF", foreground=text, padding=(8, 7), relief="flat")
    style.map("Treeview", background=[("selected", "#CFE0FF")], foreground=[("selected", navy)])
    style.configure("Vertical.TScrollbar", background="#C8D8F2", troughcolor="#F3F7FF", arrowcolor=navy)


def make_card(parent, title, padding=12):
    """White card with a pale blue title strip. Place the outer frame; fill the body."""
    outer = tk.Frame(parent, bg="#FFFFFF", highlightbackground="#C8D8F2", highlightthickness=1)
    head = tk.Frame(outer, bg="#E5EFFF")
    head.pack(fill="x")
    tk.Label(head, text="●", bg="#E5EFFF", fg="#1769E8", font=("Segoe UI", 12)).pack(side="left", padx=(14, 8), pady=8)
    tk.Label(head, text=title, bg="#E5EFFF", fg="#14294B", font=("Segoe UI", 13, "bold")).pack(side="left")
    body = ttk.Frame(outer, padding=padding)
    body.pack(fill="both", expand=True)
    return outer, body


def style_buttons(widget):
    """Colour ttk buttons by what they do. Commands are left as they are."""
    if isinstance(widget, ttk.Button):
        label = str(widget.cget("text")).casefold()
        if label.startswith(("delete", "bad", "set bad")):
            widget.configure(style="Danger.TButton")
        elif label.startswith(("good", "set good", "add to database")):
            widget.configure(style="Success.TButton")
        elif label.startswith(("save", "search", "filter", "assess")):
            widget.configure(style="Primary.TButton")
        elif label.startswith(("clear", "reset", "don't", "browse", "refresh", "edit")):
            widget.configure(style="Secondary.TButton")
    for child in widget.winfo_children():
        style_buttons(child)


def stripe_rows(tree):
    tree.tag_configure("alt", background="#F7FAFF")
    for index, item in enumerate(tree.get_children("")):
        tree.item(item, tags=("alt",) if index % 2 else ())


class ScrollablePage(ttk.Frame):
    """A simple frame with a vertical scrollbar for small screens and long forms."""
    def __init__(self, parent):
        super().__init__(parent)
        self.canvas = tk.Canvas(self, highlightthickness=0, bg="#F3F7FF")
        self.scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        self.scrollbar.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.content = ttk.Frame(self.canvas, padding=20, style="Page.TFrame")
        self.window_id = self.canvas.create_window((0, 0), window=self.content, anchor="nw")
        self.content.bind("<Configure>", lambda _event: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda event: self.canvas.itemconfigure(self.window_id, width=event.width))

    def scroll(self, event):
        amount = -1 if event.delta > 0 else 1
        if abs(event.delta) >= 120:
            amount = int(-event.delta / 120)
        self.canvas.yview_scroll(amount, "units")


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        for option, value in (("relief", "flat"), ("highlightThickness", 1), ("highlightBackground", "#C8D8F2"), ("highlightColor", "#1769E8"), ("background", "#FCFDFF"), ("font", "{Segoe UI} 10")):
            self.option_add(f"*Text.{option}", value)
        self.title("Salvaged Component Notebook")

        icon = APP_FILE.with_name("notebook.ico")
        if icon.is_file():
            try:
                self.iconbitmap(default=str(icon))
            except tk.TclError:
                LOGGER.warning("Could not set the window icon")
        self.geometry("1600x1000")
        self.minsize(1180, 760)
        self.db = connect_db()
        self.entries = {}
        self.editing_id = None
        self.category = tk.StringVar(value=CATEGORIES[0])
        self.result = tk.StringVar(value="Not tested")
        self.page_widgets = []
        self.settings = self.load_settings()
        self.custom_categories = [str(item).strip() for item in self.settings.get("categories", []) if str(item).strip()]
        self.categories = list(dict.fromkeys(CATEGORIES + self.custom_categories))
        self.api_results = []
        self.jlc_categories = None
        self.last_api_call = 0.0
        self.build()
        self.active_page = self.home_page
        self.bind_all("<MouseWheel>", self.scroll_active_page)
        self.bind_all("<Button-4>", lambda _event: self.scroll_active_page_delta(-1))
        self.bind_all("<Button-5>", lambda _event: self.scroll_active_page_delta(1))
        self.bind_all("<Control-n>", lambda _event: self.show_page("add"))
        self.bind_all("<Control-f>", lambda _event: self.focus_search())
        self.bind_all("<Control-e>", lambda _event: self.edit_selected())
        self.bind_all("<Control-s>", lambda _event: self.export_csv())
        threading.Thread(target=self.check_online, daemon=True).start()

    def load_settings(self):
        try:
            return json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}

    def save_settings(self, show_message=True):
        SETTINGS_FILE.write_text(json.dumps(self.settings, indent=2), encoding="utf-8")
        if show_message:
            messagebox.showinfo("Settings saved", "Your API key and category list are saved in settings.json beside app.py.")

    def check_online(self):
        online = False
        try:
            with socket.create_connection(("api.mouser.com", 443), timeout=2):
                online = True
        except OSError:
            pass
        self.after(0, lambda: self.online_label.config(text="Online" if online else "Offline", foreground="#5BE3A8" if online else "#FFB4B4"))

    def scroll_active_page(self, event):
        if hasattr(self, "active_page"):
            self.active_page.scroll(event)

    def scroll_active_page_delta(self, amount):
        if hasattr(self, "active_page"):
            self.active_page.canvas.yview_scroll(amount, "units")

    def build(self):
        apply_theme(self)

        shell = ttk.Frame(self)
        shell.pack(fill="both", expand=True)
        top = tk.Frame(shell, bg="#0B2C5B", height=86)
        top.pack(side="top", fill="x")
        top.pack_propagate(False)
        tk.Label(top, text="♻", bg="#0B2C5B", fg="white", font=("Segoe UI Symbol", 21, "bold")).pack(side="left", padx=(16, 10))
        title_block = tk.Frame(top, bg="#0B2C5B")
        title_block.pack(side="left")
        tk.Label(title_block, text="Salvaged Component Notebook", bg="#0B2C5B", fg="white", font=("Segoe UI", 21, "bold")).pack(anchor="w")
        self.subtitle_label = tk.Label(title_block, text="Dashboard  •  Your parts at a glance", bg="#0B2C5B", fg="#D8E8FF", font=("Segoe UI", 10))
        self.subtitle_label.pack(anchor="w")
        self.online_label = tk.Label(top, text="● Checking…", bg="#0B2C5B", fg="#D8E8FF", font=("Segoe UI", 11, "bold"))
        self.online_label.pack(side="right", padx=24)

        lower = ttk.Frame(shell)
        lower.pack(fill="both", expand=True)
        sidebar = tk.Frame(lower, bg="#123D78", width=155)
        sidebar.pack(side="left", fill="y")
        sidebar.pack_propagate(False)
        tk.Frame(sidebar, bg="#123D78", height=18).pack(fill="x")
        self.nav_buttons = {}
        for icon, label, page in (("⌂", "Home", "home"), ("▦", "Components", "all"), ("✓", "Test & Results", "test"), ("⌕", "Online Lookup", "online"), ("▧", "Photos", "photos"), ("▤", "Notes", "notes"), ("⚙", "Settings", "settings")):
            button = tk.Button(sidebar, text=f"{icon}  {label}", anchor="w", relief="flat", bd=0, padx=12, pady=11, bg="#123D78", fg="white", activebackground="#1769E8", activeforeground="white", font=("Segoe UI", 10), cursor="hand2", command=lambda p=page: self.show_page(p))
            button.pack(fill="x", padx=7, pady=3)
            self.nav_buttons[page] = button
        tk.Label(sidebar, text="● Ready\n\nSalvaged Component\nNotebook", bg="#0B2C5B", fg="#D8E8FF", justify="left", padx=14, pady=16).pack(side="bottom", fill="x", padx=10, pady=12)

        main = ttk.Frame(lower)
        main.pack(side="left", fill="both", expand=True)
        toolbar = tk.Frame(main, bg="#DFEAFC", height=59)
        toolbar.pack(side="top", fill="x")
        toolbar.pack_propagate(False)
        for icon, text, page in (("＋", "Add Component", "add"), ("⌕", "Search", "search"), ("◉", "View All", "all"), ("✓", "Test Components", "test"), ("⚙", "Settings", "settings")):
            tk.Button(toolbar, text=f"{icon}  {text}", command=lambda p=page: self.show_page(p), relief="solid", bd=1, padx=13, pady=6, bg="#FFFFFF" if page != "add" else "#16A36A", fg="#14294B" if page != "add" else "white", activebackground="#EAF2FF", font=("Segoe UI", 10, "bold")).pack(side="left", padx=(12 if page == "add" else 0, 8), pady=8)
        self.workspace = ttk.Frame(main)
        self.workspace.pack(fill="both", expand=True)
        # The reference uses the subtitle in the navy bar for the current screen;
        # keeping a second large heading here would push every card too far down.
        self.page_heading = ttk.Label(main, text="Home dashboard", font=("Segoe UI", 14, "bold"))

        self.home_page = ScrollablePage(self.workspace)
        self.home_page.pack(fill="both", expand=True)
        self.build_home_page()

        body = ScrollablePage(self.workspace)
        body.pack_forget()
        self.add_page = body
        self.add_tabs = ttk.Notebook(body.content)
        self.add_tabs.pack(fill="both", expand=True)
        self.add_info_tab = ttk.Frame(self.add_tabs, padding=8)
        self.add_test_tab = ttk.Frame(self.add_tabs, padding=10)
        self.add_online_tab = ttk.Frame(self.add_tabs, padding=10)
        self.add_tabs.add(self.add_info_tab, text="Info")
        self.add_tabs.add(self.add_test_tab, text="Test")
        self.add_tabs.add(self.add_online_tab, text="Online Find")
        left_card, left = make_card(self.add_info_tab, "Add New Component")
        left_card.pack(fill="x", expand=True)

        row = 0
        ttk.Label(left, text="Category").grid(row=row, column=0, sticky="w", pady=3)
        self.cat_box = ttk.Combobox(left, textvariable=self.category, values=self.categories, state="normal", width=37)
        self.cat_box.grid(row=row, column=1, columnspan=3, sticky="ew", pady=3)
        self.cat_box.bind("<<ComboboxSelected>>", self.update_guide)
        self.cat_box.bind("<KeyRelease>", self.update_guide)
        ttk.Button(left, text="Manage categories…", command=self.manage_categories).grid(row=row, column=4, sticky="w", padx=5, pady=3)
        row += 1
        form_columns = ttk.Frame(left)
        form_columns.grid(row=row, column=0, columnspan=4, sticky="ew")
        col_a = ttk.Frame(form_columns); col_a.pack(side="left", fill="both", expand=True, padx=(0, 12))
        col_b = ttk.Frame(form_columns); col_b.pack(side="left", fill="both", expand=True, padx=(12, 0))
        self.component_suggestion_ids = []
        left_keys = ["name", "value", "unit", "voltage_rating", "current_rating", "marking", "pinout", "reading"]
        right_keys = ["datasheet", "quantity", "package", "lcsc_part_number", "stock", "unit_price", "manufacturer", "location", "photo"]
        field_labels = dict(FIELDS)
        for host, keys in ((col_a, left_keys), (col_b, right_keys)):
            for rr, key in enumerate(keys):
                ttk.Label(host, text=field_labels[key]).grid(row=rr, column=0, sticky="w", pady=4)
                choices = {"unit": ("Ω", "kΩ", "MΩ", "pF", "nF", "µF", "µH", "mH", "V", "A"),
                           "package": ("Axial", "Radial", "DIP", "SOIC", "SOT-23", "TO-92", "TO-220", "0603", "0805")}.get(key)
                widget = ttk.Combobox(host, values=choices) if choices else ttk.Entry(host)
                widget.grid(row=rr, column=1, sticky="ew", pady=5, padx=(8, 0))
                host.columnconfigure(1, weight=1)
                self.entries[key] = widget
                if key == "name":
                    ttk.Button(host, text="Find online…", command=self.find_online_from_add).grid(row=rr, column=2, padx=4)
                    self.component_suggestions = tk.Listbox(host, height=4, exportselection=False)
                    self.component_suggestions.grid(row=rr + 1, column=1, columnspan=2, sticky="ew")
                    self.component_suggestions.grid_remove()
                    self.component_suggestions.bind("<<ListboxSelect>>", self.show_component_suggestion)
                    self.component_suggestion_hint = ttk.Label(host, text="", foreground="#60718D", wraplength=450)
                    self.component_suggestion_hint.grid(row=rr + 2, column=1, columnspan=2, sticky="w")
                    self.component_suggestion_hint.grid_remove()
                    widget.bind("<KeyRelease>", self.update_component_suggestions)
                if key in ("photo", "datasheet"):
                    ttk.Button(host, text="Browse…", command=lambda k=key: self.browse(k)).grid(row=rr, column=2, padx=4)
        note_row = max(len(left_keys), len(right_keys))
        ttk.Label(left, text="Notes / observations").grid(row=row + 1, column=0, sticky="nw", pady=5)
        note_widget = tk.Text(left, height=3, wrap="word")
        note_widget.grid(row=row + 1, column=1, columnspan=3, sticky="ew", pady=5)
        self.entries["notes"] = note_widget
        ttk.Label(left, text="Test result").grid(row=row + 2, column=0, sticky="w", pady=3)
        ttk.Combobox(left, textvariable=self.result, values=["Not tested", "Good", "Bad"], state="readonly", width=37).grid(row=row + 2, column=1, sticky="w")
        self.save_button = ttk.Button(left, text="Save component", command=self.save)
        self.save_button.grid(row=row + 2, column=3, sticky="e", pady=10)
        ttk.Button(left, text="Clear form", command=self.clear_form).grid(row=row + 2, column=2, sticky="e", pady=10)
        guide_card, guide = make_card(self.add_info_tab, "Category identification guide")
        guide_card.pack(fill="x", pady=(14, 0))
        guide_line = ttk.Frame(guide); guide_line.pack(fill="x")
        self.guide_title = ttk.Label(guide_line, text="", font=("Segoe UI", 11, "bold")); self.guide_title.pack(side="left", padx=(0, 8))
        self.guide_text = ttk.Label(guide_line, text="", wraplength=1000, justify="left"); self.guide_text.pack(side="left", fill="x", expand=True)
        ttk.Button(guide, text="Choose my category photo…", command=self.choose_guide_photo).pack(anchor="e", pady=3)
        helpers = ttk.Frame(guide); helpers.pack(anchor="e")
        ttk.Button(helpers, text="Resistor colour bands", command=self.resistor_helper).pack(side="left", padx=3)
        ttk.Button(helpers, text="Capacitor code (e.g. 104)", command=self.cap_helper).pack(side="left", padx=3)
        self.photo_preview = ttk.Label(guide, text="No category photo selected", anchor="w")
        self.photo_preview.pack(anchor="w")
        self.update_guide()

        ttk.Label(self.add_test_tab, text="Test the component in this Add form", font=("Segoe UI", 12, "bold")).pack(anchor="w")
        ttk.Label(self.add_test_tab, text="These test instructions follow the category selected on the Info tab. Your reading and result will be included when you save the component.", wraplength=780, justify="left").pack(anchor="w", pady=4)
        ttk.Label(self.add_test_tab, text="Meter setting, probe placement, safety, and expected readings:", font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(6, 2))
        self.add_test_guide = ttk.Label(self.add_test_tab, text="", wraplength=780, justify="left")
        self.add_test_guide.pack(anchor="w", fill="x", pady=4)
        ttk.Label(self.add_test_tab, text="My meter reading / observations:").pack(anchor="w", pady=(8, 2))
        self.add_test_reading = tk.Text(self.add_test_tab, height=4, wrap="word")
        self.add_test_reading.pack(fill="x")
        add_test_buttons = ttk.Frame(self.add_test_tab)
        add_test_buttons.pack(anchor="w", pady=6)
        ttk.Button(add_test_buttons, text="Assess and copy result to Info", command=self.assess_add_test).pack(side="left", padx=(0, 5))
        ttk.Button(add_test_buttons, text="Set Good", command=lambda: self.set_add_test_result("Good")).pack(side="left", padx=3)
        ttk.Button(add_test_buttons, text="Set Bad", command=lambda: self.set_add_test_result("Bad")).pack(side="left", padx=3)
        self.add_test_status = ttk.Label(self.add_test_tab, text="", wraplength=780, justify="left")
        self.add_test_status.pack(anchor="w", pady=4)
        self.update_guide()

        self.search_page = ScrollablePage(self.workspace)
        search_content = self.search_page.content
        find_card, find_body = make_card(search_content, "Find components")
        find_card.pack(fill="x", pady=(0, 14))
        self.search_heading = ttk.Label(find_body, text="Search your local database", foreground="#60718D")
        self.search_heading.pack(anchor="w")
        search_line = ttk.Frame(find_body)
        search_line.pack(fill="x", pady=8)
        ttk.Label(search_line, text="Name, marking, category, or value").pack(side="left")
        self.search_text = tk.StringVar()
        self.search_text_entry = ttk.Entry(search_line, textvariable=self.search_text, width=38)
        self.search_text_entry.pack(side="left", padx=8, fill="x", expand=True)
        self.search_text_entry.bind("<Return>", lambda _event: self.search_components())
        ttk.Button(search_line, text="Search", command=self.search_components).pack(side="left")
        ttk.Button(search_line, text="Online Find in Add", command=self.open_add_online_from_search).pack(side="left", padx=5)
        list_card, list_body = make_card(search_content, "Saved components")
        list_card.pack(fill="both", expand=True)
        local_list = ttk.Frame(list_body)
        local_list.pack(fill="both", expand=True)
        self.search_tree = ttk.Treeview(local_list, columns=("name", "category", "marking", "value", "quantity", "location", "test_result"), show="headings", height=11, selectmode="extended")
        self.search_tree.configure(show="tree headings")
        self.search_tree.heading("#0", text="Photo")
        self.search_tree.column("#0", width=48, minwidth=48, stretch=False, anchor="center")
        for col, title, width in (("name", "Name", 180), ("category", "Category", 150), ("marking", "Part marking", 160), ("value", "Value", 120), ("quantity", "Qty", 55), ("location", "Location", 130), ("test_result", "Test result", 110)):
            self.search_tree.heading(col, text=title, command=lambda c=col: self.sort_components(c))
            self.search_tree.column(col, width=width, anchor="w")
        local_scroll = ttk.Scrollbar(local_list, orient="vertical", command=self.search_tree.yview)
        self.search_tree.configure(yscrollcommand=local_scroll.set)
        local_scroll.pack(side="right", fill="y")
        self.search_tree.pack(side="left", fill="both", expand=True)
        self.search_tree.bind("<<TreeviewSelect>>", self.show_search_details)
        self.search_tree.bind("<Button-3>", self.component_context_menu)
        self.search_tree.bind("<Delete>", lambda _event: self.delete_selected())
        self.search_tree.bind("<Control-a>", self.select_all_components)
        self.search_thumbnail_images = {}
        self.search_thumbnail_generation = 0
        self.photo_placeholder = self.make_photo_placeholder()
        self.search_details = tk.Text(list_body, height=8, wrap="word", state="disabled")
        self.search_details.pack(fill="x", pady=8)
        attachment_actions = ttk.Frame(list_body)
        attachment_actions.pack(anchor="w", pady=(0, 4))
        ttk.Button(attachment_actions, text="🖼 Open saved photo", command=lambda: self.open_saved_attachment("photo")).pack(side="left", padx=(0, 5))
        ttk.Button(attachment_actions, text="📄 Open datasheet", command=lambda: self.open_saved_attachment("datasheet")).pack(side="left")
        ttk.Button(list_body, text="Copy selected result into Add form", command=self.copy_search_to_add).pack(anchor="e")
        action_line = ttk.Frame(list_body)
        action_line.pack(anchor="e", pady=(4, 0))
        ttk.Button(action_line, text="Edit selected", command=self.edit_selected).pack(side="left", padx=3)
        ttk.Button(action_line, text="Delete selected", command=self.delete_selected).pack(side="left", padx=3)
        ttk.Button(action_line, text="Export CSV", command=self.export_csv).pack(side="left", padx=3)
        self.search_rows = {}

        online_card_frame, online_box = make_card(self.add_online_tab, "Online Component Lookup")
        online_card_frame.pack(fill="both", expand=True)
        ttk.Label(online_box, text="Search a part number or marking. Select a result before using Auto-fill; fields are copied only when the source returned a value.", wraplength=900, justify="left").pack(anchor="w")
        ttk.Label(online_box, text="Mouser returns manufacturer, part number, description, category, availability and any picture/datasheet/product links. JLCSearch returns manufacturer, part number, LCSC code, description, package, stock, price and available links. Its category list is checked against result descriptions; matching subcategories are filled in and new ones are added to your category list automatically. LCSC can add package, stock, image, datasheet, price breaks and named specifications; EasyEDA can add pin names/numbers. Previous Mouser results and the JLC category list are cached for offline use.", wraplength=1050, justify="left", foreground="#60718D").pack(anchor="w", pady=(2, 5))
        online_actions = ttk.Frame(online_box)
        online_actions.pack(fill="x", pady=4)
        ttk.Button(online_actions, text="Search Mouser online", command=self.search_mouser).pack(side="left")
        ttk.Button(online_actions, text="Search component catalogs", command=self.search_jlcsearch).pack(side="left", padx=5)
        ttk.Button(online_actions, text="Auto-fill Add form", command=self.use_online_match).pack(side="left", padx=5)
        ttk.Button(online_actions, text="Save selected datasheet offline", command=self.download_selected_datasheet).pack(side="left")
        ttk.Button(online_actions, text="Open picture", command=self.open_selected_image).pack(side="left", padx=5)
        ttk.Button(online_actions, text="Save picture offline", command=self.download_selected_image).pack(side="left")
        ttk.Button(online_actions, text="Web search writing + datasheet", command=self.web_search_datasheet).pack(side="left")
        self.online_status = ttk.Label(online_box, text="No online lookup yet.", wraplength=800)
        self.online_status.pack(anchor="w", pady=3)
        online_list = ttk.Frame(online_box)
        online_list.pack(fill="x", pady=4)
        self.online_tree = ttk.Treeview(online_list, columns=("manufacturer", "part", "description", "category"), show="headings", height=6)
        for col, title, width in (("manufacturer", "Manufacturer", 130), ("part", "Part number", 150), ("description", "Description", 360), ("category", "Category", 150)):
            self.online_tree.heading(col, text=title)
            self.online_tree.column(col, width=width, anchor="w")
        online_scroll = ttk.Scrollbar(online_list, orient="vertical", command=self.online_tree.yview)
        self.online_tree.configure(yscrollcommand=online_scroll.set)
        online_scroll.pack(side="right", fill="y")
        self.online_tree.pack(side="left", fill="x", expand=True)
        self.online_tree.bind("<<TreeviewSelect>>", self.show_online_details)
        self.online_details = tk.Text(online_box, height=7, wrap="word", state="disabled")
        self.online_details.pack(fill="x")
        self.online_items = {}
        self.online_query = tk.StringVar()
        query_line = ttk.Frame(online_box)
        query_line.pack(fill="x", pady=4, before=online_actions)
        ttk.Label(query_line, text="Part number or marking:").pack(side="left")
        ttk.Entry(query_line, textvariable=self.online_query, width=45).pack(side="left", padx=6, fill="x", expand=True)

        self.test_page = ScrollablePage(self.workspace)
        test_content = self.test_page.content
        select_card, select_body = make_card(test_content, "Select Component to Test")
        select_card.pack(fill="x", pady=(0, 14))
        select_line = ttk.Frame(select_body)
        select_line.pack(fill="x", pady=5)
        ttk.Label(select_line, text="Test a component already saved:").pack(side="left")
        self.saved_test_id = tk.StringVar(value="New component (not saved yet)")
        self.saved_test_box = ttk.Combobox(select_line, textvariable=self.saved_test_id, state="readonly", width=45)
        self.saved_test_box.pack(side="left", padx=8)
        self.saved_test_box.bind("<<ComboboxSelected>>", self.load_saved_for_test)
        ttk.Button(select_line, text="Refresh list", command=self.refresh_test_list).pack(side="left")
        type_line = ttk.Frame(select_body)
        type_line.pack(fill="x", pady=8)
        ttk.Label(type_line, text="Component type:").pack(side="left")
        self.test_category = tk.StringVar(value=CATEGORIES[0])
        self.test_category_box = ttk.Combobox(type_line, textvariable=self.test_category, values=self.categories, state="normal", width=32)
        self.test_category_box.pack(side="left", padx=8)
        self.test_category_box.bind("<<ComboboxSelected>>", self.update_test_guide)
        self.test_category_box.bind("<KeyRelease>", self.update_test_guide)
        pair = ttk.Frame(test_content, style="Page.TFrame")
        pair.pack(fill="x", pady=(0, 14))
        pair.columnconfigure(0, weight=1, uniform="test")
        pair.columnconfigure(1, weight=1, uniform="test")
        steps_card, steps_body = make_card(pair, "Test Instructions")
        steps_card.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        reading_card, reading_body = make_card(pair, "Test Reading & Result")
        reading_card.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        self.test_steps = ttk.Label(steps_body, text="", wraplength=480, justify="left")
        self.test_steps.pack(anchor="nw", fill="x")
        fields_card, fields_body = make_card(test_content, "Component information")
        fields_card.pack(fill="x")
        ttk.Label(fields_body, text="Fill these for a new part, or edit the loaded saved component.", foreground="#60718D").pack(anchor="w", pady=(0, 6))
        self.test_fields_frame = ttk.Frame(fields_body)
        self.test_fields_frame.pack(fill="x")
        self.test_entries = {}
        for i, (key, label) in enumerate(FIELDS):
            rr, cc = divmod(i, 4)
            cell = ttk.Frame(self.test_fields_frame)
            cell.grid(row=rr, column=cc, sticky="ew", padx=3, pady=2)
            ttk.Label(cell, text=label).pack(anchor="w")
            if key == "notes":
                widget = tk.Text(cell, height=2, width=20, wrap="word")
            else:
                widget = ttk.Entry(cell, width=20)
            widget.pack(fill="x")
            self.test_entries[key] = widget
        for cc in range(4):
            self.test_fields_frame.columnconfigure(cc, weight=1)
        ttk.Label(reading_body, text="My meter reading / observations:").pack(anchor="w", pady=(8, 2))
        self.test_reading = tk.Text(reading_body, height=3, wrap="word")
        self.test_reading.pack(fill="x")
        self.refresh_test_list()
        ttk.Button(reading_body, text="Assess reading", command=self.assess_test).pack(anchor="w", pady=8)
        self.test_assessment = ttk.Label(reading_body, text="", wraplength=480, justify="left")
        self.test_assessment.pack(anchor="w", fill="x", pady=4)
        self.test_verdict = ttk.Frame(reading_body)
        ttk.Label(self.test_verdict, text="Your judgment is needed:").pack(side="left", padx=(0, 8))
        ttk.Button(self.test_verdict, text="Good", command=lambda: self.finish_assessment("Good")).pack(side="left", padx=3)
        ttk.Button(self.test_verdict, text="Bad", command=lambda: self.finish_assessment("Bad")).pack(side="left", padx=3)
        self.test_verdict.pack_forget()
        self.test_decision = ttk.Frame(reading_body)
        ttk.Label(self.test_decision, text="Add this tested part to your database?").pack(side="left", padx=(0, 10))
        ttk.Button(self.test_decision, text="Add to database", command=self.add_tested_component).pack(side="left", padx=3)
        ttk.Button(self.test_decision, text="Don't add", command=self.discard_test).pack(side="left", padx=3)
        self.test_decision.pack_forget()
        self.update_test_guide()

        self.settings_page = ScrollablePage(self.workspace)
        settings_content = self.settings_page.content
        settings_grid = ttk.Frame(settings_content, style="Page.TFrame"); settings_grid.pack(fill="both", expand=True)
        cards = []
        for position, title in enumerate(("Appearance", "Database", "Online Lookup", "Data & Export")):
            outer, card_body = make_card(settings_grid, title)
            outer.grid(row=position // 2, column=position % 2, sticky="nsew", padx=8, pady=8)
            cards.append(card_body)
        appearance, database_card, online_card, data_card = cards
        settings_grid.columnconfigure(0, weight=1); settings_grid.columnconfigure(1, weight=1)
        settings_grid.rowconfigure(0, weight=1); settings_grid.rowconfigure(1, weight=1)
        ttk.Label(appearance, text="Theme: Blue and white").pack(anchor="w", pady=5)
        ttk.Label(appearance, text="Text: Segoe UI, comfortable size").pack(anchor="w", pady=5)
        ttk.Label(appearance, text="Categories: type in any editable category picker to find or add a category.", wraplength=520).pack(anchor="w", pady=5)
        ttk.Label(database_card, text=f"Database location: {DB_FILE}", wraplength=520, justify="left").pack(anchor="w", pady=5)
        ttk.Button(database_card, text="Back up database…", command=self.backup_database).pack(anchor="w", pady=5)
        ttk.Label(database_card, text="Backup creates a separate copy and keeps the current database in place.", wraplength=520).pack(anchor="w", pady=5)
        ttk.Label(online_card, text="Mouser Search API key (optional)").pack(anchor="w", pady=(2, 4))
        self.api_key_var = tk.StringVar(value=self.settings.get("mouser_api_key", ""))
        ttk.Entry(online_card, textvariable=self.api_key_var, width=65, show="*").pack(anchor="w", fill="x")
        ttk.Button(online_card, text="Save API key", command=self.save_api_settings).pack(anchor="w", pady=5)
        ttk.Button(online_card, text="Open Mouser API signup", command=lambda: self.open_url("https://www.mouser.com/en/api-search/")).pack(anchor="w", pady=3)
        ttk.Label(online_card, text="Lookup sources and fields:\n• Mouser Search API — key required; may return manufacturer, manufacturer/Mouser part numbers, description, category, availability and datasheet, image or product links.\n• JLCSearch / TSCircuit catalog — no key; may return manufacturer, part number, LCSC code, description, package, stock, price and links. Its cached category taxonomy is matched against descriptions to find subcategories; unlisted subcategories are added automatically.\n• LCSC product detail — no key; may add package, stock, datasheet, image, price breaks and named specifications.\n• EasyEDA pin data — no key; may add pin names/numbers when an LCSC code exists.\n• Offline cache — previously returned Mouser searches and JLC category taxonomy.\n• Browser fallback — opens a web search for the marking and datasheet.", wraplength=550, justify="left").pack(anchor="w", pady=4)
        ttk.Label(data_card, text="Export format: CSV (UTF-8)").pack(anchor="w", pady=5)
        ttk.Label(data_card, text="Datasheets and photos can be saved locally and opened offline.", wraplength=520).pack(anchor="w", pady=5)
        ttk.Button(data_card, text="Export component database to CSV…", command=self.export_csv).pack(anchor="w", pady=5)

        self.photos_page = ScrollablePage(self.workspace)
        self.build_photos_page()
        self.notes_page = ScrollablePage(self.workspace)
        self.build_notes_page()
        style_buttons(self)
        self.active_page = self.home_page
        self.show_page("home")

    def browse(self, key):
        path = filedialog.askopenfilename(title="Choose file", filetypes=[("All files", "*.*")])
        if path:
            self.set_entry(key, path)

    def clear_form(self):
        for key, _label in FIELDS:
            self.set_entry(key, "")
        self.category.set(CATEGORIES[0])
        self.result.set("Not tested")
        self.editing_id = None
        self.save_button.config(text="Save component")
        if hasattr(self, "component_suggestions"):
            self.component_suggestions.grid_remove()
            self.component_suggestion_hint.grid_remove()
        self.update_guide()

    def backup_database(self):
        target = filedialog.asksaveasfilename(title="Back up component database", defaultextension=".db", initialfile="components_backup.db", filetypes=[("SQLite database", "*.db"), ("All files", "*.*")])
        if not target:
            return
        try:
            self.db.commit()
            shutil.copy2(DB_FILE, target)
            messagebox.showinfo("Backup complete", f"Database backup saved to:\n{target}")
        except OSError as exc:
            messagebox.showerror("Backup failed", str(exc))

    def show_page(self, page):
        pages = {"home": self.home_page, "add": self.add_page, "search": self.search_page, "all": self.search_page, "test": self.test_page, "online": self.add_page, "photos": self.photos_page, "notes": self.notes_page, "settings": self.settings_page}
        for widget in pages.values():
            widget.pack_forget()
        target = pages.get(page, self.home_page)
        target.pack(fill="both", expand=True)
        self.active_page = target
        titles = {"home": "Home dashboard", "add": "Add or edit component", "search": "Search components", "all": "Component library", "test": "Testing bench & results", "online": "Online component lookup", "photos": "Component photo library", "notes": "Notes & observations", "settings": "Settings"}
        self.page_heading.config(text=titles.get(page, "Home dashboard"))
        subtitles = {"home": "Dashboard  •  Your parts at a glance", "add": "Add  •  Edit  •  Record component details", "search": "Search  •  Find parts in your local collection", "all": "Component library  •  Browse and manage saved parts", "test": "Testing bench  •  Record measurements and condition", "online": "Find datasheets, part numbers and supplier information", "photos": "Photo library  •  Visual records of salvaged parts", "notes": "Notebook  •  Repair notes and observations", "settings": "Preferences  •  Database, lookup and application options"}
        self.subtitle_label.config(text=subtitles.get(page, ""))
        for nav_page, button in self.nav_buttons.items():
            active = nav_page == page or (page == "search" and nav_page == "all")
            button.configure(bg="#1769E8" if active else "#123D78")
        if page in ("search", "all"):
            is_all = page == "all"
            self.search_heading.config(text="All saved components" if is_all else "Name, marking, category, value, part number, package or manufacturer")
            self.search_text.set("")
            self.search_components(show_all=is_all)
        elif page == "test":
            self.refresh_test_list()
        elif page == "settings":
            pass
        elif page == "online":
            self.add_tabs.select(self.add_online_tab)
            self.online_query.set("")
        elif page == "photos":
            self.refresh_photos()
        elif page == "home":
            self.refresh_home()

    def build_home_page(self):
        content = self.home_page.content
        cards = tk.Frame(content, bg="#F3F7FF")
        cards.pack(fill="x", pady=(0, 9))
        self.dashboard_stats = {}
        for key, label, icon, color in (("total", "Components", "■", "#1769E8"), ("good", "Tested OK", "✓", "#16A36A"), ("review", "Needs review", "!", "#F08A24"), ("photos", "Photos", "●", "#8055D9")):
            card = tk.Frame(cards, bg="white", highlightbackground="#C8D8F2", highlightthickness=1, height=90)
            card.pack(side="left", fill="both", expand=True, padx=(0, 8))
            card.pack_propagate(False)
            dot = tk.Canvas(card, width=48, height=48, bg="white", highlightthickness=0)
            dot.create_oval(2, 2, 46, 46, fill=color, outline=color)
            dot.create_text(24, 24, text=icon, fill="white", font=("Segoe UI", 15, "bold"))
            dot.pack(side="left", padx=(16, 14))
            text = tk.Frame(card, bg="white"); text.pack(side="left", anchor="center")
            value = tk.Label(text, text="0", bg="white", fg="#14294B", font=("Segoe UI", 20, "bold")); value.pack(anchor="w")
            tk.Label(text, text=label, bg="white", fg="#14294B", font=("Segoe UI", 10)).pack(anchor="w")
            self.dashboard_stats[key] = value

        body = tk.Frame(content, bg="#F3F7FF")
        body.pack(fill="both", expand=True)
        center = tk.Frame(body, bg="#F3F7FF")
        center.pack(side="left", fill="both", expand=True, padx=(0, 9))
        side = tk.Frame(body, bg="#F3F7FF", width=330)
        side.pack(side="right", fill="y")
        side.pack_propagate(False)

        form = tk.Frame(center, bg="white", highlightbackground="#C8D8F2", highlightthickness=1)
        form.pack(fill="x")
        head = tk.Frame(form, bg="#E5EFFF", height=38); head.pack(fill="x"); head.pack_propagate(False)
        tk.Label(head, text="●  Add or Edit Component", bg="#E5EFFF", fg="#14294B", font=("Segoe UI", 12, "bold")).pack(side="left", padx=12, pady=7)
        tk.Label(form, text="Enter the information you know. Optional fields can be left blank.", bg="white", fg="#60718D", font=("Segoe UI", 9)).pack(anchor="w", padx=15, pady=(8, 3))
        fields_grid = tk.Frame(form, bg="white"); fields_grid.pack(fill="x", padx=12)
        self.home_entries = {}
        left_fields = (("category", "Category"), ("name", "Name"), ("value", "Value"), ("unit", "Unit"), ("voltage_rating", "Voltage rating"), ("current_rating", "Current rating"), ("package", "Package / footprint"), ("manufacturer", "Manufacturer"))
        right_fields = (("datasheet", "Datasheet link or PDF"), ("quantity", "Quantity"), ("location", "Storage location"), ("photo", "Photo path"))
        for col, field_group in enumerate((left_fields, right_fields)):
            host = tk.Frame(fields_grid, bg="white"); host.grid(row=0, column=col, sticky="nsew", padx=(0, 12) if col == 0 else (12, 0))
            host.columnconfigure(1, weight=1)
            for row, (key, label) in enumerate(field_group):
                tk.Label(host, text=label, bg="white", fg="#14294B", font=("Segoe UI", 9, "bold")).grid(row=row, column=0, sticky="w", padx=(0, 8), pady=3)
                widget = ttk.Combobox(host, values=self.categories, state="normal") if key == "category" else ttk.Entry(host)
                widget.grid(row=row, column=1, sticky="ew", pady=3)
                if key == "category": widget.set(CATEGORIES[0])
                if key == "quantity": widget.insert(0, "1")
                self.home_entries[key] = widget
        fields_grid.columnconfigure(0, weight=1); fields_grid.columnconfigure(1, weight=1)
        tk.Label(form, text="Notes / observations", bg="white", fg="#14294B", font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=15, pady=(5, 2))
        self.home_notes = tk.Text(form, height=2, wrap="word", relief="solid", bd=1, highlightthickness=1, highlightbackground="#C8D8F2", font=("Segoe UI", 9))
        self.home_notes.pack(fill="x", padx=15)
        actions = tk.Frame(form, bg="white"); actions.pack(anchor="e", padx=12, pady=8)
        ttk.Button(actions, text="Save Component", command=self.save_home_component).pack(side="left", padx=4)
        ttk.Button(actions, text="Reset", command=self.reset_home_form).pack(side="left", padx=4)

        def side_card(title):
            frame = tk.Frame(side, bg="white", highlightbackground="#C8D8F2", highlightthickness=1)
            frame.pack(fill="x", pady=(0, 9))
            bar = tk.Frame(frame, bg="#E5EFFF", height=38); bar.pack(fill="x"); bar.pack_propagate(False)
            tk.Label(bar, text=title, bg="#E5EFFF", fg="#14294B", font=("Segoe UI", 11, "bold")).pack(side="left", padx=12, pady=7)
            return frame
        quick = side_card("⚡  Quick Actions")
        for text, page in (("⌕   Search Component", "search"), ("＋   Open Add Form", "add"), ("▤   View Database", "all"), ("⇧   Export CSV", "all")):
            tk.Button(quick, text=text, anchor="w", command=self.export_csv if text.startswith("⇧") else lambda p=page: self.show_page(p), bg="#F7F9FE", fg="#14294B", activebackground="#DCE9FF", relief="solid", bd=1, padx=12, pady=7, font=("Segoe UI", 9)).pack(fill="x", padx=10, pady=4)
        activity = side_card("◷  Recent Activity")
        self.activity_labels = []
        for _ in range(4):
            label = tk.Label(activity, text="", bg="white", fg="#14294B", anchor="w", justify="left", wraplength=285, font=("Segoe UI", 9))
            label.pack(fill="x", padx=12, pady=5); self.activity_labels.append(label)
        ttk.Button(activity, text="View All Components", command=lambda: self.show_page("all")).pack(anchor="e", padx=8, pady=6)
        tip = side_card("💡  Tip")
        tk.Label(tip, text="Use Search to find components by name, value, category, marking or storage location.", bg="white", fg="#14294B", justify="left", wraplength=285, font=("Segoe UI", 9)).pack(fill="x", padx=12, pady=10)

    def reset_home_form(self):
        for key, widget in self.home_entries.items():
            widget.delete(0, "end")
            if key == "category": widget.set(CATEGORIES[0])
            elif key == "quantity": widget.insert(0, "1")
        self.home_notes.delete("1.0", "end")

    def save_home_component(self):
        name = self.home_entries["name"].get().strip()
        category = self.home_entries["category"].get().strip()
        if not name or not category:
            messagebox.showerror("Missing information", "Enter at least a component name and category.")
            return
        try:
            quantity = int(self.home_entries["quantity"].get() or "1")
            if quantity < 0: raise ValueError
        except ValueError:
            messagebox.showerror("Quantity", "Quantity must be a whole number of zero or more.")
            return
        values = {key: "" for key, _label in FIELDS}
        for key, widget in self.home_entries.items(): values[key] = widget.get().strip()
        values["notes"] = self.home_notes.get("1.0", "end-1c").strip()
        values["test_result"] = "Not tested"
        values["quantity"] = quantity
        values["category"] = category
        self.insert_or_add_quantity(values)
        self.db.commit()
        self.refresh_home()
        self.refresh_test_list()
        self.reset_home_form()
        messagebox.showinfo("Saved", "Component saved in the local database.")

    def refresh_home(self):
        total = self.db.execute("SELECT COUNT(*) FROM components").fetchone()[0]
        good = self.db.execute("SELECT COUNT(*) FROM components WHERE test_result='Good'").fetchone()[0]
        review = self.db.execute("SELECT COUNT(*) FROM components WHERE test_result IN ('Bad','Not tested','Not sure')").fetchone()[0]
        photos = self.db.execute("SELECT COUNT(*) FROM components WHERE COALESCE(photo,'')<>''").fetchone()[0]
        for key, value in (("total", total), ("good", good), ("review", review), ("photos", photos)):
            self.dashboard_stats[key].config(text=str(value))
        if hasattr(self, "activity_labels"):
            rows = self.db.execute("SELECT name,category,test_result FROM components ORDER BY id DESC LIMIT 4").fetchall()
            for index, label in enumerate(self.activity_labels):
                if index < len(rows):
                    name, category, result = rows[index]
                    label.config(text=f"●  Added {category} ({name})\n    Test result: {result or 'Not tested'}")
                else:
                    label.config(text="Add a part to see recent activity here.")

    def build_photos_page(self):
        page = self.photos_page.content
        top_card, top_body = make_card(page, "Component Photo Library")
        top_card.pack(fill="x", pady=(0, 14))
        saved_card, content = make_card(page, "Saved Photos")
        saved_card.pack(fill="both", expand=True)
        bar = ttk.Frame(top_body); bar.pack(fill="x")
        self.photo_filter = tk.StringVar()
        ttk.Entry(bar, textvariable=self.photo_filter).pack(side="left", fill="x", expand=True, padx=(0, 6))
        ttk.Button(bar, text="Filter", command=self.refresh_photos).pack(side="left", padx=3)
        ttk.Button(bar, text="Open selected photo", command=self.open_gallery_photo).pack(side="left", padx=3)
        self.gallery_grid = ttk.Frame(content); self.gallery_grid.pack(fill="x")
        self.tile_images = []
        self.gallery_tree = ttk.Treeview(content, columns=("name", "category", "path"), show="headings", height=6, selectmode="extended")
        for key, title, width in (("name", "Component", 220), ("category", "Category", 170), ("path", "Photo path", 480)):
            self.gallery_tree.heading(key, text=title); self.gallery_tree.column(key, width=width)
        self.gallery_tree.pack(fill="both", expand=True, pady=5)
        self.gallery_tree.bind("<<TreeviewSelect>>", self.show_gallery_photo)
        self.gallery_preview = ttk.Label(content, text="Select a component photo", anchor="center")
        self.gallery_preview.pack(fill="x", ipady=15)

    def refresh_photos(self):
        term = self.photo_filter.get().strip()
        self.gallery_tree.delete(*self.gallery_tree.get_children())
        sql = "SELECT id,name,category,photo FROM components WHERE COALESCE(photo,'')<>''"
        args = ()
        if term:
            sql += " AND (name LIKE ? OR category LIKE ? OR photo LIKE ?)"; args = (f"%{term}%",)*3
        for row in self.db.execute(sql + " ORDER BY name COLLATE NOCASE", args):
            self.gallery_tree.insert("", "end", iid=str(row[0]), values=row[1:])
        stripe_rows(self.gallery_tree)
        self.build_photo_tiles()

    def build_photo_tiles(self):
        for child in self.gallery_grid.winfo_children():
            child.destroy()
        self.tile_images = []
        for index, item in enumerate(self.gallery_tree.get_children("")):
            name, _category, path = self.gallery_tree.item(item, "values")
            picture = None
            try:
                if Image and Path(path).is_file():
                    with Image.open(path) as source:
                        source.thumbnail((210, 130))
                        picture = ImageTk.PhotoImage(source)
                    self.tile_images.append(picture)
            except Exception:
                LOGGER.warning("No tile preview for %s", path)
            tile = tk.Button(self.gallery_grid, text=name, compound="top", bg="#F5F8FF", fg="#14294B", activebackground="#DCE9FF",
                             relief="solid", bd=1, font=("Segoe UI", 10, "bold"), wraplength=220, cursor="hand2",
                             command=lambda i=item: self.gallery_tree.selection_set(i))
            if picture:
                tile.configure(image=picture)
            else:
                tile.configure(text=f"▧\n\n{name}", height=7, width=24)
            tile.grid(row=index // 4, column=index % 4, sticky="nsew", padx=8, pady=8)
        for column in range(4):
            self.gallery_grid.columnconfigure(column, weight=1, uniform="tile")

    def show_gallery_photo(self, _event=None):
        selected = self.gallery_tree.selection()
        if not selected:
            return
        path = self.gallery_tree.item(selected[0], "values")[2]
        try:
            if Image and Path(path).is_file():
                image = Image.open(path); image.thumbnail((500, 260)); self.gallery_photo_image = ImageTk.PhotoImage(image)
                self.gallery_preview.config(image=self.gallery_photo_image, text="")
            else:
                self.gallery_preview.config(image="", text=path)
        except Exception:
            self.gallery_preview.config(image="", text=path)

    def open_gallery_photo(self):
        selected = self.gallery_tree.selection()
        if selected:
            path = self.gallery_tree.item(selected[0], "values")[2]
            self.open_url(Path(path).resolve().as_uri() if Path(path).exists() else path)

    def build_notes_page(self):
        page = self.notes_page.content
        list_card, content = make_card(page, "Notes & Observations")
        list_card.pack(fill="x", pady=(0, 14))
        bar = ttk.Frame(content); bar.pack(fill="x", pady=4)
        self.note_search = tk.StringVar()
        ttk.Entry(bar, textvariable=self.note_search).pack(side="left", fill="x", expand=True, padx=(0, 6))
        ttk.Button(bar, text="Search notes", command=self.refresh_notes).pack(side="left", padx=3)
        ttk.Button(bar, text="New note", command=self.new_note).pack(side="left", padx=3)
        self.notes_tree = ttk.Treeview(content, columns=("date", "component", "title", "category"), show="headings", height=8, selectmode="extended")
        for key, title, width in (("date", "Date", 150), ("component", "Related component", 200), ("title", "Title", 260), ("category", "Category", 150)):
            self.notes_tree.heading(key, text=title); self.notes_tree.column(key, width=width)
        self.notes_tree.pack(fill="both", expand=True, pady=5)
        self.notes_tree.bind("<<TreeviewSelect>>", self.load_note)
        self.notes_tree.bind("<Button-3>", self.note_context_menu)
        editor_card, editor = make_card(page, "Note details"); editor_card.pack(fill="x")
        self.note_id = None
        self.note_title = tk.StringVar(); self.note_category = tk.StringVar(value="Repair")
        line = ttk.Frame(editor); line.pack(fill="x")
        ttk.Label(line, text="Title").pack(side="left"); ttk.Entry(line, textvariable=self.note_title, width=36).pack(side="left", padx=5)
        ttk.Label(line, text="Category").pack(side="left"); ttk.Entry(line, textvariable=self.note_category, width=22).pack(side="left", padx=5)
        ttk.Label(editor, text="Related component").pack(anchor="w", pady=(6, 0))
        self.note_component = ttk.Combobox(editor, state="readonly", width=60)
        self.note_component.pack(anchor="w")
        ttk.Label(editor, text="Notes / observations").pack(anchor="w", pady=(6, 0))
        self.note_content = tk.Text(editor, height=5, wrap="word"); self.note_content.pack(fill="x")
        buttons = ttk.Frame(editor); buttons.pack(anchor="e", pady=5)
        ttk.Button(buttons, text="Save note", command=self.save_note).pack(side="left", padx=3)
        ttk.Button(buttons, text="Delete note", command=self.delete_note).pack(side="left", padx=3)
        self.refresh_notes()

    def refresh_notes(self):
        if not hasattr(self, "notes_tree"): return
        self.notes_tree.delete(*self.notes_tree.get_children())
        term = self.note_search.get().strip()
        sql = "SELECT n.id,n.created_at,COALESCE(c.name,''),n.title,n.category FROM notes n LEFT JOIN components c ON c.id=n.component_id"
        args = ()
        if term: sql += " WHERE n.title LIKE ? OR n.content LIKE ? OR n.category LIKE ? OR c.name LIKE ?"; args = (f"%{term}%",)*4
        for row in self.db.execute(sql + " ORDER BY n.updated_at DESC", args):
            self.notes_tree.insert("", "end", iid=str(row[0]), values=row[1:])
        stripe_rows(self.notes_tree)
        comps = self.db.execute("SELECT id,name FROM components ORDER BY name COLLATE NOCASE").fetchall()
        self.note_component_ids = {f"{name} [#{cid}]": cid for cid,name in comps}
        self.note_component["values"] = ["No component"] + list(self.note_component_ids)

    def new_note(self):
        self.note_id = None; self.note_title.set(""); self.note_category.set("Repair")
        self.note_content.delete("1.0", "end"); self.note_component.set("No component")

    def load_note(self, _event=None):
        selected = self.notes_tree.selection()
        if not selected: return
        row = self.db.execute("SELECT id,component_id,title,category,content FROM notes WHERE id=?", (selected[0],)).fetchone()
        if not row: return
        self.note_id = row[0]; self.note_title.set(row[2]); self.note_category.set(row[3] or "")
        self.note_content.delete("1.0", "end"); self.note_content.insert("1.0", row[4] or "")
        choice = next((label for label,cid in self.note_component_ids.items() if cid == row[1]), "No component")
        self.note_component.set(choice)

    def save_note(self):
        title = self.note_title.get().strip()
        if not title:
            messagebox.showinfo("Title needed", "Enter a title for this note."); return
        component_id = self.note_component_ids.get(self.note_component.get())
        values = (component_id,title,self.note_category.get().strip(),self.note_content.get("1.0","end-1c").strip())
        if self.note_id:
            self.db.execute("UPDATE notes SET component_id=?,title=?,category=?,content=?,updated_at=CURRENT_TIMESTAMP WHERE id=?", values+(self.note_id,))
        else:
            self.db.execute("INSERT INTO notes(component_id,title,category,content) VALUES(?,?,?,?)", values)
        self.db.commit(); self.refresh_notes(); messagebox.showinfo("Saved", "Note saved locally.")

    def delete_note(self):
        if self.note_id and messagebox.askyesno("Delete note", "Delete this note?"):
            self.db.execute("DELETE FROM notes WHERE id=?",(self.note_id,)); self.db.commit(); self.new_note(); self.refresh_notes()

    def open_url(self, url):
        import webbrowser
        webbrowser.open(url)

    def save_api_settings(self):
        self.settings["mouser_api_key"] = self.api_key_var.get().strip()
        try:
            self.save_settings()
        except OSError as exc:
            messagebox.showerror("Could not save settings", str(exc))

    def search_mouser(self):
        query = self.online_query.get().strip()
        if not query:
            messagebox.showinfo("Enter a search", "Type the part number or writing on the component in the search box first.")
            return
        key = self.settings.get("mouser_api_key", "").strip()
        if not key:
            cached = self.read_cached_lookup(query)
            if cached:
                self.show_online_results(cached, f"Showing saved offline matches for '{query}'. Add a key in Settings for new online searches.")
            else:
                self.online_status.config(text="No Mouser key is saved. Add one in Settings, or use the browser search option described below.")
            return
        if time.monotonic() - self.last_api_call < 2.1:
            self.online_status.config(text="Please wait a moment between Mouser searches (the API allows up to 30 calls per minute).")
            return
        self.last_api_call = time.monotonic()
        self.online_status.config(text="Searching Mouser…")
        self.online_tree.delete(*self.online_tree.get_children())
        threading.Thread(target=self.fetch_mouser, args=(query, key), daemon=True).start()

    def search_jlcsearch(self):
        query = self.online_query.get().strip() or self.get_entry("marking") or self.get_entry("name")
        if not query:
            messagebox.showinfo("Enter a part marking", "Enter a part name or marking on the Info tab first.")
            self.add_tabs.select(self.add_info_tab)
            return
        self.online_status.config(text="Searching JLCSearch community catalog…")
        self.online_tree.delete(*self.online_tree.get_children())
        self.online_details.config(state="normal")
        self.online_details.delete("1.0", "end")
        self.online_details.config(state="disabled")
        threading.Thread(target=self.fetch_jlcsearch, args=(query,), daemon=True).start()

    def fetch_jlcsearch(self, query):
        url = "https://jlcsearch.tscircuit.com/api/search?" + parse.urlencode({"q": query, "limit": 20, "full": "true"})
        try:
            # The service rejects urllib's default Python-urllib user agent with
            # HTTP 403. A descriptive application agent is accepted by the API.
            req = request.Request(
                url,
                headers={
                    "Accept": "application/json",
                    "User-Agent": "SalvagedComponentNotebook/1.0",
                },
            )
            with request.urlopen(req, timeout=15) as response:
                data = json.loads(response.read().decode("utf-8"))
            parts = data.get("components", []) if isinstance(data, dict) else []
            taxonomy = self.get_jlc_category_taxonomy()
            normalized = []
            for part in parts:
                api_category = part.get("subcategory_name") or part.get("subcategory") or part.get("category", "")
                if not api_category:
                    api_category = self.find_jlc_taxonomy_category(part.get("description", ""), taxonomy)
                normalized.append({
                    "Manufacturer": part.get("manufacturer", ""),
                    "ManufacturerPartNumber": part.get("mfr", ""),
                    "LCSCPartNumber": format_lcsc_number(part.get("lcsc")),
                    "Description": part.get("description", ""),
                    "Category": api_category,
                    "DataSheetUrl": part.get("datasheet_url", ""),
                    "ImagePath": part.get("image_url", ""),
                    "ProductDetailUrl": part.get("product_url", ""),
                    "Package": part.get("package", ""),
                    "Stock": part.get("stock", ""),
                    "UnitPrice": part.get("price1", part.get("price", "")),
                    "_source": "JLCSearch",
                    "_raw": part,
                })
            self.after(0, lambda: self.show_add_jlc_results(normalized, query))
        except error.HTTPError as exc:
            code = exc.code
            self.after(0, lambda: self.online_status.config(text=f"JLCSearch returned HTTP {code}. The service refused the request; check your connection or try again later."))
        except (error.URLError, TimeoutError, OSError, json.JSONDecodeError, AttributeError) as exc:
            LOGGER.exception("JLCSearch lookup failed for %r", query)
            self.after(0, lambda: self.online_status.config(text=f"JLCSearch request for '{query}' failed. Check the connection and try again."))
        except Exception as exc:
            LOGGER.exception("Unexpected JLCSearch error for %r", query)
            self.after(0, lambda message=str(exc): self.online_status.config(text=f"JLCSearch error: {message}. See app.log for details."))

    def get_jlc_category_taxonomy(self):
        """Read the JLCSearch category list, refreshing and caching it when online."""
        if self.jlc_categories is not None:
            return self.jlc_categories
        cached = []
        try:
            cached_data = json.loads(JLC_CATEGORY_CACHE_FILE.read_text(encoding="utf-8"))
            if isinstance(cached_data, list):
                cached = cached_data
        except (OSError, json.JSONDecodeError):
            pass
        try:
            url = "https://jlcsearch.tscircuit.com/categories/list.json"
            req = request.Request(url, headers={"Accept": "application/json", "User-Agent": "SalvagedComponentNotebook/1.0"})
            with request.urlopen(req, timeout=12) as response:
                payload = json.loads(response.read().decode("utf-8"))
            categories = payload.get("categories", []) if isinstance(payload, dict) else []
            if isinstance(categories, list) and categories:
                cached = [item for item in categories if isinstance(item, dict)]
                JLC_CATEGORY_CACHE_FILE.write_text(json.dumps(cached, ensure_ascii=False, indent=2), encoding="utf-8")
        except (error.URLError, TimeoutError, OSError, json.JSONDecodeError):
            if not cached:
                LOGGER.info("JLCSearch category taxonomy is unavailable; category matching will use returned descriptions")
        self.jlc_categories = cached
        return cached

    @staticmethod
    def find_jlc_taxonomy_category(description, taxonomy):
        """Find the most specific JLC category label explicitly present in a result description."""
        text = re.sub(r"[^a-z0-9]+", " ", str(description or "").casefold()).strip()
        if not text:
            return ""
        candidates = []
        for item in taxonomy or []:
            for key in ("subcategory", "category"):
                label = str(item.get(key) or "").strip()
                normalized = re.sub(r"[^a-z0-9]+", " ", label.casefold()).strip()
                if len(normalized) < 6 or normalized in {"modules", "other", "others", "old batch", "global sourcing parts"}:
                    continue
                if normalized in text:
                    candidates.append((len(normalized), label))
        return max(candidates, default=(0, ""))[1]

    def show_add_jlc_results(self, parts, query):
        self.online_items = {str(i): part for i, part in enumerate(parts)}
        self.online_tree.delete(*self.online_tree.get_children())
        for iid, part in self.online_items.items():
            self.online_tree.insert("", "end", iid=iid, values=(part.get("Manufacturer", ""), part.get("ManufacturerPartNumber", ""), part.get("Description", ""), part.get("Category", "")))
        self.online_status.config(text=f"JLCSearch returned {len(parts)} possible match(es) for '{query}'. Confirm part markings before filling Info.")

    def show_add_online_details(self, _event=None):
        selected = self.online_tree.selection()
        part = self.online_items.get(selected[0]) if selected else None
        if not part:
            return
        raw = part.get("_raw", {})
        lines = [f"{key}: {value}" for key, value in raw.items() if value not in (None, "")]
        self.online_details.config(state="normal")
        self.online_details.delete("1.0", "end")
        self.online_details.insert("1.0", "\n".join(lines) or "No additional fields were returned.")
        self.online_details.config(state="disabled")

    def find_online_from_add(self):
        """Open online search using the part marking/name already being entered."""
        query = self.get_entry("marking") or self.get_entry("name")
        if not query:
            messagebox.showinfo("Enter a name or marking", "Type a part name or marking first.")
            return
        self.online_query.set(query)
        self.add_tabs.select(self.add_online_tab)
        self.search_jlcsearch()

    def update_component_suggestions(self, _event=None):
        """Show saved parts with similar names/markings while the user types."""
        query = self.get_entry("name").strip()
        if len(query) < 2:
            self.component_suggestions.grid_remove()
            self.component_suggestion_hint.grid_remove()
            self.component_suggestion_ids = []
            return

        pattern = f"%{query}%"
        rows = self.db.execute(
            """SELECT id, name, category, marking, package, lcsc_part_number, manufacturer, quantity
               FROM components
               WHERE name LIKE ? COLLATE NOCASE OR marking LIKE ? COLLATE NOCASE
                  OR lcsc_part_number LIKE ? COLLATE NOCASE OR manufacturer LIKE ? COLLATE NOCASE
               ORDER BY CASE WHEN name LIKE ? COLLATE NOCASE THEN 0 ELSE 1 END,
                        name COLLATE NOCASE
               LIMIT 8""",
            (pattern, pattern, pattern, pattern, f"{query}%"),
        ).fetchall()
        self.component_suggestions.delete(0, "end")
        self.component_suggestion_ids = []
        for component_id, name, category, marking, package, lcsc, manufacturer, quantity in rows:
            display = f"{name}  |  {marking or lcsc or 'no code'}  |  {package or category}  |  qty {quantity}"
            self.component_suggestions.insert("end", display)
            self.component_suggestion_ids.append(component_id)
        if rows:
            self.component_suggestions.grid()
        else:
            self.component_suggestions.grid_remove()
            self.component_suggestion_hint.grid_remove()

    def show_component_suggestion(self, _event=None):
        """Selecting a suggestion reveals its saved quantity without changing the form."""
        selection = self.component_suggestions.curselection()
        if not selection:
            return
        component_id = self.component_suggestion_ids[selection[0]]
        row = self.db.execute(
            "SELECT name, category, value, unit, voltage_rating, current_rating, marking, quantity, location, package, lcsc_part_number, manufacturer "
            "FROM components WHERE id=?",
            (component_id,),
        ).fetchone()
        if row:
            self.component_suggestion_hint.config(
                text=(f"Saved match: {row[0]} · {row[6] or 'no marking'} · {row[1]} · "
                      f"quantity {row[7]} · {row[9] or 'package unknown'} · "
                      f"{row[10] or 'no LCSC code'} · {row[11] or 'manufacturer unknown'} · "
                      f"location {row[8] or 'not recorded'}")
            )
            self.component_suggestion_hint.grid()

    def insert_or_add_quantity(self, values):
        """Insert a new part, or let the user add its quantity to a saved match."""
        name = values.get("name", "")
        marking = (values.get("marking") or "").strip().casefold()
        candidates = self.db.execute(
            """SELECT id, name, category, marking, quantity FROM components
               WHERE lower(trim(name))=lower(trim(?))
                  OR (coalesce(trim(marking), '') <> ''
                      AND lower(trim(marking))=lower(trim(?)))
               ORDER BY id""",
            (name, marking),
        ).fetchall()

        existing = None
        normalized_name = name.strip().casefold()
        for candidate in candidates:
            old_marking = (candidate[3] or "").strip().casefold()
            same_marking = bool(marking) and marking == old_marking
            same_name = (
                candidate[1].strip().casefold() == normalized_name
                and (not marking or not old_marking or marking == old_marking)
            )
            if same_marking or same_name:
                existing = candidate
                break

        if existing:
            component_id, old_name, category, old_marking, old_quantity = existing
            added_quantity = int(values.get("quantity") or 1)
            if messagebox.askyesno(
                "Matching component already saved",
                f"This looks like the saved component:\n\n"
                f"{old_name}  |  {old_marking or 'no marking'}  |  {category}\n"
                f"Current quantity: {old_quantity}\n"
                f"Quantity being added: {added_quantity}\n\n"
                "Add this quantity to the saved component?",
                default="yes",
            ):
                self.db.execute(
                    "UPDATE components SET quantity=coalesce(quantity, 0)+? WHERE id=?",
                    (added_quantity, component_id),
                )
                return True

        columns = ",".join(COMPONENT_COLUMNS)
        placeholders = ",".join("?" for _ in COMPONENT_COLUMNS)
        self.db.execute(
            f"INSERT INTO components ({columns}) VALUES ({placeholders})",
            [values.get(column, "") for column in COMPONENT_COLUMNS],
        )
        return False

    def update_component_values(self, component_id, values):
        columns = [column for column in COMPONENT_COLUMNS if column in values]
        assignments = ",".join(f"{column}=?" for column in columns)
        self.db.execute(
            f"UPDATE components SET {assignments} WHERE id=?",
            [values[column] for column in columns] + [component_id],
        )

    def fill_add_from_online(self):
        self.use_online_match()

    def fetch_mouser(self, query, key):
        url = "https://api.mouser.com/api/v1.0/search/keyword?" + parse.urlencode({"apiKey": key})
        body = {"SearchByKeywordRequest": {"keyword": query, "records": 20, "startingRecord": 0, "searchOptions": "None", "searchWithYourSignUpLanguage": ""}}
        try:
            req = request.Request(url, data=json.dumps(body).encode("utf-8"), headers={"Content-Type": "application/json", "Accept": "application/json"}, method="POST")
            with request.urlopen(req, timeout=15) as response:
                data = json.loads(response.read().decode("utf-8"))
            search_results = data.get("SearchResults", {})
            parts = search_results.get("Parts", []) if isinstance(search_results, dict) else []
            message = f"Mouser returned {len(parts)} possible match(es). Check details before choosing one." if parts else f"No matches returned for '{query}'. Try the browser search."
            self.after(0, lambda: self.cache_and_show(query, parts, message))
        except error.HTTPError as exc:
            code = exc.code
            message = "Mouser rejected the request. Check your API key in Settings." if code in (401, 403) else f"Mouser returned HTTP {code}. Try again later."
            self.after(0, lambda: self.show_cached_lookup(query, message))
        except (error.URLError, TimeoutError, OSError, json.JSONDecodeError):
            message = "Could not reach Mouser. You are offline or the service is unavailable."
            self.after(0, lambda: self.show_cached_lookup(query, message))

    def cache_and_show(self, query, parts, message):
        self.db.execute("INSERT OR REPLACE INTO lookup_cache (query, results_json) VALUES (?, ?)", (query.casefold(), json.dumps(parts)))
        self.db.commit()
        self.show_online_results(parts, message)

    def show_cached_lookup(self, query, message):
        cached = self.read_cached_lookup(query)
        self.show_online_results(cached, message + (" Showing cached matches." if cached else ""))

    def read_cached_lookup(self, query):
        row = self.db.execute("SELECT results_json FROM lookup_cache WHERE query=?", (query.casefold(),)).fetchone()
        if not row:
            return []
        try:
            return json.loads(row[0])
        except json.JSONDecodeError:
            return []

    def show_online_results(self, parts, message):
        self.api_results = parts
        self.online_items = {}
        self.online_tree.delete(*self.online_tree.get_children())
        for index, part in enumerate(parts):
            iid = str(index)
            self.online_items[iid] = part
            self.online_tree.insert("", "end", iid=iid, values=(part.get("Manufacturer", ""), part.get("ManufacturerPartNumber", ""), part.get("Description", ""), part.get("Category", "")))
        self.online_status.config(text=message)
        self.online_details.config(state="normal")
        self.online_details.delete("1.0", "end")
        self.online_details.insert("1.0", "Select a match to inspect its description, manufacturer, image link, and datasheet link.")
        self.online_details.config(state="disabled")

    def selected_online_part(self):
        selected = self.online_tree.selection()
        return self.online_items.get(selected[0]) if selected else None

    def show_online_details(self, _event=None):
        part = self.selected_online_part()
        if not part:
            return
        labels = ("Description", "Manufacturer", "ManufacturerPartNumber", "MouserPartNumber", "Category", "Availability", "DataSheetUrl", "ImagePath", "ProductDetailUrl")
        labels += ("LCSCPartNumber", "Package", "Stock", "UnitPrice")
        lines = [f"Source: {part.get('_source', 'Mouser Search API')}" ]
        lines.extend(f"{key}: {part.get(key, '')}" for key in labels if part.get(key))
        if part.get("Pinout"):
            lines.append("Pinout:\n" + part["Pinout"])
        if part.get("_Parameters"):
            lines.extend(f"{item.get('name')}: {item.get('value')}" for item in part["_Parameters"])
        self.online_details.config(state="normal")
        self.online_details.delete("1.0", "end")
        self.online_details.insert("1.0", "\n".join(lines) or "Mouser returned no detail fields for this match.")
        self.online_details.config(state="disabled")

    def use_online_match(self):
        selected = self.online_tree.selection()
        part = self.online_items.get(selected[0]) if selected else None
        if not part:
            messagebox.showinfo("Choose a match", "Select an online result first.")
            return
        iid = selected[0]
        lcsc = part.get("LCSCPartNumber", "")
        if not lcsc:
            self.apply_online_part(iid, part, "Only the selected catalog's available details were found.")
            return
        self.online_status.config(text="Looking up extra datasheet, image, specs, and pin details…")
        threading.Thread(target=self.fetch_component_enrichment, args=(iid, dict(part)), daemon=True).start()

    def fetch_component_enrichment(self, iid, part):
        """Enrich a selected catalog match using public LCSC and EasyEDA data."""
        code = format_lcsc_number(part.get("LCSCPartNumber"))
        failures = []
        headers = {"Accept": "application/json", "User-Agent": "SalvagedComponentNotebook/1.0"}

        try:
            url = "https://wmsc.lcsc.com/ftps/wm/product/detail?" + parse.urlencode({"productCode": code})
            req = request.Request(url, headers=headers)
            with request.urlopen(req, timeout=18) as response:
                payload = json.loads(response.read().decode("utf-8"))
            detail = payload.get("result", {}) if isinstance(payload, dict) else {}
            if detail:
                part["LCSCPartNumber"] = detail.get("productCode") or code
                part["ManufacturerPartNumber"] = detail.get("productModel") or part.get("ManufacturerPartNumber", "")
                part["Manufacturer"] = detail.get("brandNameEn") or part.get("Manufacturer", "")
                part["Package"] = detail.get("encapStandard") or part.get("Package", "")
                part["DataSheetUrl"] = detail.get("pdfUrl") or detail.get("pdfLinkUrl") or part.get("DataSheetUrl", "")
                part["Stock"] = detail.get("stockNumber", part.get("Stock", ""))
                images = detail.get("productImages") or []
                if images:
                    part["ImagePath"] = images[0]
                price_levels = detail.get("productPriceList") or []
                if price_levels:
                    part["UnitPrice"] = "; ".join(
                        f"{level.get('ladder', '?')}+: ${level.get('usdPrice', level.get('productPrice', ''))}"
                        for level in price_levels if isinstance(level, dict)
                    )
                parameters = detail.get("paramVOList") or []
                part["_Parameters"] = [
                    {"name": item.get("paramNameEn", ""), "value": item.get("paramValueEn", "")}
                    for item in parameters if isinstance(item, dict) and item.get("paramValueEn") not in (None, "", "-")
                ]
                voltage_specs = [f"{item['name']}: {item['value']}" for item in part["_Parameters"] if "voltage" in item["name"].casefold() or item["name"].casefold().startswith(("vds", "vgs", "vce", "vr"))]
                current_specs = [f"{item['name']}: {item['value']}" for item in part["_Parameters"] if "current" in item["name"].casefold()]
                value_specs = [f"{item['name']}: {item['value']}" for item in part["_Parameters"] if any(token in item["name"].casefold() for token in ("resistance", "capacitance", "inductance"))]
                if voltage_specs:
                    part["VoltageRating"] = "; ".join(voltage_specs)
                if current_specs:
                    part["CurrentRating"] = "; ".join(current_specs)
                if value_specs:
                    part["Value"] = "; ".join(value_specs)
                part["ProductDetailUrl"] = f"https://www.lcsc.com/product-detail/?{parse.urlencode({'productCode': code})}"
            else:
                failures.append("LCSC detail")
        except (error.URLError, TimeoutError, OSError, json.JSONDecodeError, AttributeError):
            LOGGER.exception("LCSC detail lookup failed for %s", code)
            failures.append("LCSC detail")
        except Exception:
            LOGGER.exception("Unexpected LCSC detail response for %s", code)
            failures.append("LCSC detail")

        try:
            url = f"https://jlcsearch.tscircuit.com/api/easyeda_components/{parse.quote(code)}"
            req = request.Request(url, headers=headers)
            with request.urlopen(req, timeout=18) as response:
                payload = json.loads(response.read().decode("utf-8"))
            pinout = self.extract_easyeda_pinout(payload)
            if pinout:
                part["Pinout"] = pinout
            else:
                failures.append("EasyEDA pin data")
        except (error.URLError, TimeoutError, OSError, json.JSONDecodeError, AttributeError, TypeError):
            LOGGER.exception("EasyEDA pin data lookup failed for %s", code)
            failures.append("EasyEDA pin data")
        except Exception:
            LOGGER.exception("Unexpected EasyEDA response for %s", code)
            failures.append("EasyEDA pin data")

        try:
            self.after(0, lambda: self.apply_online_part(iid, part, failures))
        except tk.TclError:
            LOGGER.exception("Could not update the closed lookup window for %s", code)

    @staticmethod
    def extract_easyeda_pinout(payload):
        wrapper = payload.get("easyeda_component_details", {}) if isinstance(payload, dict) else {}
        easyeda = wrapper.get("easyeda_json", {}) if isinstance(wrapper, dict) else {}
        data = easyeda.get("dataStr", {}) if isinstance(easyeda, dict) else {}
        if not data and isinstance(payload, dict):
            result = payload.get("result", {})
            data = result.get("dataStr", {}) if isinstance(result, dict) else {}
        if isinstance(data, str):
            try:
                data = json.loads(data)
            except json.JSONDecodeError:
                return ""
        shapes = data.get("shape", []) if isinstance(data, dict) else []
        if isinstance(shapes, str):
            shapes = [shapes]
        pins = []
        seen = set()
        for shape in shapes:
            if not isinstance(shape, str) or not shape.startswith("P~"):
                continue
            sections = shape.split("^^")
            name_fields = sections[3].split("~") if len(sections) > 3 else []
            number_fields = sections[4].split("~") if len(sections) > 4 else []
            pin_name = name_fields[4].strip() if len(name_fields) > 4 else ""
            pin_number = number_fields[4].strip() if len(number_fields) > 4 else ""
            if not pin_name and not pin_number:
                continue
            label = f"{pin_number}: {pin_name}" if pin_number and pin_name and pin_number != pin_name else (pin_name or pin_number)
            if label not in seen:
                seen.add(label)
                pins.append(label)
        return "\n".join(pins)

    def apply_online_part(self, iid, part, failures=None):
        self.online_items[iid] = part
        name = part.get("ManufacturerPartNumber") or part.get("LCSCPartNumber") or part.get("MouserPartNumber") or part.get("Description")
        if name:
            self.set_entry("name", name)
        category_source = part.get("_source") or "Mouser Search API"
        category = str(part.get("Category") or "").strip()
        category_context = " ".join(str(part.get(key) or "") for key in ("Category", "Description", "ManufacturerPartNumber", "LCSCPartNumber", "MouserPartNumber"))
        specific_category = self.api_category_match(category_context)
        if category:
            if specific_category:
                category_note = self.select_mapped_api_category(specific_category, category_source, category)
            else:
                category_note = self.apply_api_category(category, category_source)
        else:
            if specific_category:
                category_note = self.select_mapped_api_category(specific_category, f"returned data from {category_source}")
            else:
                self.category.set("other")
                category_note = f"{category_source} returned no usable category; selected 'other' for you to review."
        for field, keys in {
            "manufacturer": ("Manufacturer",),
            "marking": ("ManufacturerPartNumber",),
            "datasheet": ("DataSheetUrl",),
            "photo": ("ImagePath",),
            "package": ("Package", "PackageName"),
            "lcsc_part_number": ("LCSCPartNumber",),
            "stock": ("Stock", "Availability"),
            "unit_price": ("UnitPrice", "Price", "PriceBreaks"),
            "pinout": ("Pinout",),
        }.items():
            value = next((part.get(key) for key in keys if part.get(key) not in (None, "")), "")
            if value != "":
                self.set_entry(field, value)
        for field, key in (("value", "Value"), ("voltage_rating", "VoltageRating"), ("current_rating", "CurrentRating")):
            if part.get(key) and not self.get_entry(field):
                self.set_entry(field, part[key])

        description = part.get("Description", "")
        note_lines = [f"Description: {description}"] if description else []
        product_url = part.get("ProductDetailUrl", "")
        if product_url:
            note_lines.append(f"Product page: {product_url}")
        parameters = part.get("_Parameters", [])
        if parameters:
            note_lines.append("API parameters:")
            note_lines.extend(f"  {item['name']}: {item['value']}" for item in parameters)
        current_notes = self.get_entry("notes")
        if note_lines and not current_notes:
            self.set_entry("notes", "\n".join(note_lines))
        elif note_lines and "API lookup details:" not in current_notes:
            self.set_entry("notes", current_notes + "\n\nAPI lookup details:\n" + "\n".join(note_lines))
        self.update_guide()
        self.add_tabs.select(self.add_info_tab)
        self.show_online_details()
        if failures:
            self.online_status.config(text="Available details filled. " + category_note + " Some sources had no data: " + ", ".join(failures) + ". Review the fields before saving.")
        else:
            self.online_status.config(text="Available details filled from the online catalogs. " + category_note + " Review or edit the fields, then save when ready.")

    def apply_api_category(self, api_category, source):
        """Map common catalog labels; add new API categories automatically."""
        mapped = self.api_category_match(api_category)
        if mapped:
            return self.select_mapped_api_category(mapped, source, api_category)
        self.add_category(api_category, select=True)
        return f"Added API category '{api_category}' to your category list."

    def select_mapped_api_category(self, mapped, source, original=""):
        known = next((item for item in self.categories if item.casefold() == mapped.casefold()), None)
        if known:
            self.category.set(known)
        else:
            self.add_category(mapped, select=True)
            known = mapped
        if original and known.casefold() != original.casefold():
            return f"Mapped API category '{original}' to '{known}' from {source}."
        return f"Category set to '{known}' from {source}."

    def api_category_match(self, api_category):
        """Return a standard category from an explicit API category or class label."""
        api_category = str(api_category or "").strip()
        if not api_category:
            return None
        text = re.sub(r"[^a-z0-9]+", " ", api_category.casefold()).strip()
        words = set(text.split())
        known = next((item for item in self.categories if item.casefold() == api_category.casefold()), None)
        if known:
            return known

        mapped = None
        if "mosfet" in text or "metal oxide semiconductor" in text or re.search(r"\bIRF[A-Z0-9-]+\b", api_category.upper()):
            mapped = "MOSFET"
        elif "zener" in text or re.search(r"\b1N47\d{2}A?\b", api_category.upper()):
            mapped = "Zener"
        elif "optocoupler" in text or "opto coupler" in text or "optoisolator" in text:
            mapped = "optocoupler"
        elif "led" in words or "light emitting diode" in text:
            mapped = "LED"
        elif "integrated circuit" in text or "ics" in words or "microcontroller" in text or "timer" in text or re.search(r"\b(?:NE|LM|TLC|ICM)555[A-Z0-9-]*\b", api_category.upper()):
            mapped = "IC"
        elif "voltage regulator" in text:
            mapped = "voltage regulator"
        elif "electrolytic" in text and "capacitor" in text:
            mapped = "electrolytic capacitor"
        elif "ceramic" in text and "capacitor" in text:
            mapped = "ceramic capacitor"
        elif "film" in words and "capacitor" in text:
            mapped = "film capacitor"
        elif "capacitor" in text:
            mapped = "capacitor"
        elif "resistor" in text:
            mapped = "resistor"
        elif "transistor" in text or "bjt" in words:
            mapped = "transistor"
        elif "diode" in text:
            mapped = "diode"
        else:
            for word, category_name in (
                ("battery", "battery"), ("relay", "relay"), ("inductor", "inductor"),
                ("transformer", "transformer"), ("connector", "connector"),
                ("thermistor", "thermistor"), ("varistor", "varistor"),
                ("fuse", "fuse"), ("fan", "fan"), ("switch", "switch"),
                ("potentiometer", "potentiometer"), ("breadboard", "breadboard"),
            ):
                if word in text:
                    mapped = category_name
                    break
        return mapped

    def ask_manual_category(self, source):
        answer = simpledialog.askstring(
            "Choose a component category",
            f"{source} did not return a usable category. Type an existing category, or type a new category name to create it:",
            initialvalue=self.category.get(),
            parent=self,
        )
        if answer is None:
            return
        answer = answer.strip()
        if not answer:
            messagebox.showinfo("Category needed", "The component category is still blank. Choose one in the Info tab before saving.")
            return
        existing = next((item for item in self.categories if item.casefold() == answer.casefold()), None)
        if existing:
            self.category.set(existing)
        else:
            self.add_category(answer, select=True)

    def manage_categories(self):
        answer = simpledialog.askstring(
            "Add a category",
            "Type the category name to add to your personal category list:",
            parent=self,
        )
        if answer is not None and answer.strip():
            self.add_category(answer.strip(), select=True)

    def add_category(self, name, select=False):
        name = name.strip()
        if not name:
            return
        existing = next((item for item in self.categories if item.casefold() == name.casefold()), None)
        chosen = existing or name
        if not existing:
            self.custom_categories.append(name)
            self.categories = list(dict.fromkeys(CATEGORIES + self.custom_categories))
            self.settings["categories"] = self.custom_categories
            self.save_settings(show_message=False)
            self.cat_box["values"] = self.categories
            self.home_entries["category"]["values"] = self.categories
            self.test_category_box["values"] = self.categories
        if select:
            self.category.set(chosen)
            self.update_guide()

    def open_selected_image(self):
        part = self.selected_online_part()
        url = (part or {}).get("ImagePath", "")
        if url:
            self.open_url(url)
        else:
            messagebox.showinfo("No image link", "This result did not include a picture URL.")

    def download_selected_image(self):
        part = self.selected_online_part()
        url = (part or {}).get("ImagePath", "")
        if not url:
            messagebox.showinfo("No image link", "This result did not include a picture URL.")
            return
        self.online_status.config(text="Downloading picture…")
        threading.Thread(target=self.download_part_image, args=(url, part), daemon=True).start()

    def download_part_image(self, url, part):
        try:
            with request.urlopen(url, timeout=20) as response:
                data = response.read(10 * 1024 * 1024 + 1)
                content_type = response.headers.get_content_type()
            if len(data) > 10 * 1024 * 1024:
                raise ValueError("Picture exceeds 10 MB.")
            suffix = {"image/png": ".png", "image/gif": ".gif", "image/jpeg": ".jpg", "image/webp": ".webp"}.get(content_type, ".img")
            folder = APP_FILE.with_name("photos")
            folder.mkdir(exist_ok=True)
            stem = "".join(char if char.isalnum() or char in "-_" else "_" for char in (part.get("ManufacturerPartNumber") or "component"))[:80]
            path = folder / f"{stem or 'component'}{suffix}"
            path.write_bytes(data)
            self.after(0, lambda: self.part_image_saved(path))
        except (error.URLError, OSError, ValueError):
            self.after(0, lambda: self.online_status.config(text="Could not save this picture. Check your connection and try again."))

    def part_image_saved(self, path):
        self.set_entry("photo", str(path))
        self.online_status.config(text=f"Picture saved offline: {path}")

    def web_search_datasheet(self):
        query = self.online_query.get().strip()
        if not query:
            messagebox.showinfo("Enter a search", "Type the writing on the part first.")
            return
        self.open_url("https://www.google.com/search?q=" + parse.quote_plus(query + " datasheet"))

    def open_add_online_from_search(self):
        self.online_query.set(self.search_text.get().strip())
        self.show_page("add")
        self.add_tabs.select(self.add_online_tab)

    def export_csv(self):
        path = filedialog.asksaveasfilename(title="Export component database", defaultextension=".csv", filetypes=[("CSV files", "*.csv")])
        if not path:
            return
        columns = ["id"] + COMPONENT_COLUMNS
        rows = self.db.execute(f"SELECT {','.join(columns)} FROM components ORDER BY name COLLATE NOCASE").fetchall()
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as file:
                writer = csv.writer(file)
                writer.writerow(columns)
                writer.writerows(rows)
            messagebox.showinfo("Export complete", f"Exported {len(rows)} component(s) to CSV.")
        except OSError as exc:
            messagebox.showerror("Export failed", str(exc))

    def download_selected_datasheet(self):
        part = self.selected_online_part()
        url = (part or {}).get("DataSheetUrl", "")
        if not url:
            messagebox.showinfo("No datasheet link", "This Mouser result did not include a datasheet URL.")
            return
        self.online_status.config(text="Downloading datasheet…")
        threading.Thread(target=self.download_datasheet, args=(url, part), daemon=True).start()

    def download_datasheet(self, url, part):
        try:
            with request.urlopen(url, timeout=20) as response:
                data = response.read(20 * 1024 * 1024 + 1)
            if len(data) > 20 * 1024 * 1024:
                raise ValueError("Datasheet exceeds 20 MB.")
            folder = APP_FILE.with_name("datasheets")
            folder.mkdir(exist_ok=True)
            stem = "".join(char if char.isalnum() or char in "-_" else "_" for char in (part.get("ManufacturerPartNumber") or "datasheet"))[:80]
            path = folder / f"{stem or 'datasheet'}.pdf"
            path.write_bytes(data)
            self.after(0, lambda: self.datasheet_saved(path))
        except (error.URLError, OSError, ValueError):
            self.after(0, lambda: self.online_status.config(text="Could not save this datasheet. Check your connection and try again."))

    def datasheet_saved(self, path):
        self.online_status.config(text=f"Datasheet saved offline: {path}")
        self.set_entry("datasheet", str(path))

    def update_test_guide(self, _event=None):
        category = self.test_category.get().strip()
        steps = TEST_GUIDES.get(category, "Choose a component type. For an added category, identify its exact part and consult reliable part information before testing.")
        self.test_steps.config(text=steps)

    def assess_test(self):
        self.test_decision.pack_forget()
        self.test_verdict.pack_forget()
        self.test_assessed = None
        category = self.test_category.get().strip()
        reading = self.test_reading.get("1.0", "end-1c").strip()
        if not reading:
            messagebox.showinfo("Enter a reading", "Type your meter reading or observation first.")
            return
        status, explanation = self.evaluate_reading(category, reading)
        self.set_test_field("reading", reading)
        if status is None:
            self.test_assessed = None
            self.test_assessment.config(text=f"Reading: {reading}. {explanation}")
            self.test_decision.pack_forget()
            self.test_verdict.pack(anchor="w", pady=8)
        else:
            self.finish_assessment(status, explanation, reading)

    def evaluate_reading(self, category, reading):
        status = None
        explanation = "A basic meter reading alone cannot confirm this part is good. Compare it with the exact part's datasheet or a known-good part."
        low = reading.lower().replace(" ", "")
        if category == "fuse":
            if "ol" in low or "open" in low or "no beep" in low:
                status, explanation = "Bad", "An open reading means the fuse link is broken. Confirm the fuse is isolated from the circuit."
            elif "beep" in low or "0" in low:
                status, explanation = "Good", "Continuity/near-zero resistance is consistent with an intact fuse. Check its rating and note that this does not test it under load."
        elif category in ("diode", "Zener", "optocoupler"):
            if "short" in low or low in ("0", "0.0", "0.00", "0.000", "0v"):
                status, explanation = "Bad", "A near-zero reading in both directions can indicate a short. Verify polarity, mode, and isolation before deciding."
            elif "ol" in low and ("reverse" in low or "back" in low):
                status, explanation = "Good", "OL in reverse is expected for many diode junctions, but check the forward reading and exact device type too."
            elif any(x in low for x in ("0.5", "0.6", "0.7", "0.8")) and ("forward" in low or "red" in low):
                status, explanation = "Good", "A forward drop in this range is common for silicon junctions. Verify reverse behaviour and the part type; this is not a full functional test."
        elif category == "resistor":
            if "ol" in low or "open" in low:
                status, explanation = "Bad", "An isolated resistor should have a finite resistance. Confirm the meter range and that it is disconnected from parallel circuit paths."
            elif "0.00" in low or "short" in low:
                status, explanation = "Bad", "Near-zero resistance may indicate a short or a very low-value resistor. Compare with its marked value."
        elif category in ("inductor", "transformer", "connector"):
            if "ol" in low or "open" in low:
                status, explanation = "Bad", "An open reading can indicate a broken winding/contact if you are measuring a path that should be continuous. Verify pinout and isolation."
            elif "beep" in low or "continuity" in low:
                status, explanation = "Good", "Continuity is consistent with an intact path, but it does not rule out shorted turns or other faults."
        return status, explanation

    def finish_assessment(self, status, explanation=None, reading=None):
        if reading is None:
            reading = self.test_reading.get("1.0", "end-1c").strip()
        if explanation is None:
            explanation = "You selected this result because the reading did not give a clear automatic verdict."
        self.test_assessed = (status, explanation)
        self.test_verdict.pack_forget()
        self.test_assessment.config(text=f"Assessment: {status}. {explanation}")
        self.test_decision.pack(anchor="w", pady=8)

    def add_tested_component(self):
        if not getattr(self, "test_assessed", None):
            return
        name = self.get_test_field("name")
        if not name:
            messagebox.showinfo("Name needed", "Enter a name in Component fields before saving the test.")
            return
        status, _explanation = self.test_assessed
        reading = self.test_reading.get("1.0", "end-1c").strip()
        values = {key: self.get_test_field(key) for key, _label in FIELDS}
        values["reading"] = reading
        try:
            quantity = int(values["quantity"] or "1")
            if quantity < 0:
                raise ValueError
        except ValueError:
            messagebox.showerror("Quantity", "Quantity must be a whole number of zero or more.")
            return
        db_values = dict(values)
        db_values.update({"name": name, "category": self.test_category.get().strip() or "other", "quantity": quantity, "test_result": status, "reading": reading})
        if self.test_record_id:
            self.update_component_values(self.test_record_id, db_values)
            saved_message = "The existing component was updated with the test result and component fields."
        else:
            merged = self.insert_or_add_quantity(db_values)
            saved_message = (
                "The quantity was added to the saved component, and the test result was recorded."
                if merged else "The new component and its test result were saved."
            )
        self.db.commit()
        messagebox.showinfo("Saved", saved_message)
        self.test_decision.pack_forget()
        self.test_assessed = None
        self.refresh_test_list()

    def discard_test(self):
        self.test_decision.pack_forget()
        self.test_verdict.pack_forget()
        self.test_assessed = None
        self.test_assessment.config(text="Test result not added to the database.")

    def search_components(self, show_all=False):
        term = "" if show_all else self.search_text.get().strip()
        self.search_thumbnail_generation += 1
        thumbnail_generation = self.search_thumbnail_generation
        self.search_thumbnail_images = {}
        self.search_tree.delete(*self.search_tree.get_children())
        self.search_rows = {}
        columns = "id," + ",".join(COMPONENT_COLUMNS)
        if term:
            pattern = f"%{term}%"
            rows = self.db.execute(f"SELECT {columns} FROM components WHERE name LIKE ? OR marking LIKE ? OR category LIKE ? OR value LIKE ? OR lcsc_part_number LIKE ? OR package LIKE ? OR manufacturer LIKE ? OR stock LIKE ? OR unit_price LIKE ? ORDER BY name COLLATE NOCASE", (pattern, pattern, pattern, pattern, pattern, pattern, pattern, pattern, pattern)).fetchall()
        else:
            rows = self.db.execute(f"SELECT {columns} FROM components ORDER BY name COLLATE NOCASE").fetchall()
        for row in rows:
            item_id = row[0]
            self.search_rows[str(item_id)] = row
            display_value = " ".join(str(part) for part in (row[3], row[4]) if part)
            image = self.photo_placeholder if row[COMPONENT_INDEX["photo"]] else ""
            self.search_tree.insert("", "end", iid=str(item_id), text="", image=image, values=(row[1], row[2], row[7], display_value, row[10], row[COMPONENT_INDEX["location"]] or "", row[COMPONENT_INDEX["test_result"]] or "Not tested"))
            if image and Image is not None:
                threading.Thread(
                    target=self.fetch_search_thumbnail,
                    args=(str(item_id), row[COMPONENT_INDEX["photo"]], thumbnail_generation),
                    daemon=True,
                ).start()
        stripe_rows(self.search_tree)
        self.search_details.config(state="normal")
        self.search_details.delete("1.0", "end")
        self.search_details.insert("1.0", f"{len(rows)} saved component(s). Select a row to see its saved details.")
        self.search_details.config(state="disabled")

    def make_photo_placeholder(self):
        icon = tk.PhotoImage(width=32, height=26)
        icon.put("#f1f4f7", to=(0, 0, 32, 26))
        icon.put("#7b8794", to=(0, 0, 32, 2))
        icon.put("#7b8794", to=(0, 24, 32, 26))
        icon.put("#7b8794", to=(0, 0, 2, 26))
        icon.put("#7b8794", to=(30, 0, 32, 26))
        icon.put("#72a86a", to=(5, 16, 14, 22))
        icon.put("#72a86a", to=(12, 12, 20, 22))
        icon.put("#6b98c5", to=(21, 7, 26, 12))
        return icon

    def fetch_search_thumbnail(self, iid, source, generation):
        try:
            if source.casefold().startswith(("http://", "https://")):
                req = request.Request(source, headers={"User-Agent": "SalvagedComponentNotebook/1.0"})
                with request.urlopen(req, timeout=15) as response:
                    data = response.read(10 * 1024 * 1024 + 1)
                if len(data) > 10 * 1024 * 1024:
                    raise ValueError("Image is larger than 10 MB")
            else:
                path = Path(source).expanduser()
                if not path.is_file():
                    return
                with path.open("rb") as image_file:
                    data = image_file.read(10 * 1024 * 1024 + 1)
                if len(data) > 10 * 1024 * 1024:
                    raise ValueError("Image is larger than 10 MB")
            with Image.open(io.BytesIO(data)) as image:
                image.thumbnail((40, 32), Image.Resampling.LANCZOS)
                output = io.BytesIO()
                image.convert("RGBA").save(output, format="PNG")
                png_data = output.getvalue()
            self.after(0, lambda: self.show_search_thumbnail(iid, generation, png_data))
        except Exception:
            LOGGER.exception("Could not create component thumbnail for item %s", iid)

    def show_search_thumbnail(self, iid, generation, png_data):
        if generation != self.search_thumbnail_generation or not self.search_tree.exists(iid):
            return
        try:
            with Image.open(io.BytesIO(png_data)) as decoded:
                image = ImageTk.PhotoImage(decoded.copy(), master=self)
            self.search_thumbnail_images[iid] = image
            self.search_tree.item(iid, image=image)
        except tk.TclError:
            LOGGER.exception("Could not display component thumbnail for item %s", iid)

    def show_search_details(self, _event=None):
        selected = self.search_tree.selection()
        if not selected:
            return
        row = self.search_rows[selected[0]]
        labels = ["ID"] + [dict(FIELDS).get(column, {"category": "Category", "test_result": "Test result"}.get(column, column.replace("_", " ").title())) for column in COMPONENT_COLUMNS]
        text = "\n".join(f"{label}: {value or '—'}" for label, value in zip(labels, row))
        self.search_details.config(state="normal")
        self.search_details.delete("1.0", "end")
        self.search_details.insert("1.0", text)
        self.search_details.config(state="disabled")

    def open_saved_attachment(self, field):
        selected = self.search_tree.selection()
        if not selected:
            messagebox.showinfo("Choose a component", "Select a saved component first.")
            return
        row = self.search_rows[selected[0]]
        value = row[COMPONENT_INDEX[field]]
        if not value:
            messagebox.showinfo("No saved file", f"This component has no {field} saved.")
            return
        if value.casefold().startswith(("http://", "https://")):
            self.open_url(value)
            return
        path = Path(value).expanduser()
        if not path.is_file():
            messagebox.showerror("File not found", f"The saved {field} file could not be found:\n{path}")
            return
        self.open_url(path.resolve().as_uri())

    def edit_selected(self):
        selected = self.search_tree.selection()
        if not selected:
            messagebox.showinfo("Choose a component", "Select a row first.")
            return
        row = self.search_rows[selected[0]]
        self.category.set(row[2])
        for key, _label in FIELDS:
            self.set_entry(key, row[COMPONENT_INDEX[key]] or "")
        result = row[COMPONENT_INDEX["test_result"]]
        self.result.set(result if result in ("Good", "Bad") else "Not tested")
        self.editing_id = row[0]
        self.save_button.config(text="Save changes")
        self.update_guide()
        self.show_page("add")

    def delete_selected(self):
        selected = self.search_tree.selection()
        if not selected:
            messagebox.showinfo("Choose components", "Select one or more rows. Use Ctrl-click or Shift-click to select several.")
            return
        labels = [str(self.search_rows[item][1]) for item in selected]
        preview = "\n".join(f"• {name}" for name in labels[:8])
        if len(labels) > 8:
            preview += f"\n• and {len(labels) - 8} more"
        if messagebox.askyesno("Delete selected components", f"Permanently delete {len(labels)} selected component(s)?\n\n{preview}\n\nRelated notes will be kept but unlinked."):
            ids = [self.search_rows[item][0] for item in selected]
            self.db.executemany("UPDATE notes SET component_id=NULL WHERE component_id=?", ((item_id,) for item_id in ids))
            self.db.executemany("DELETE FROM components WHERE id=?", ((item_id,) for item_id in ids))
            self.db.commit()
            self.search_components(show_all=self.search_heading.cget("text").startswith("View All"))
            self.refresh_test_list()
            self.refresh_home()
            self.refresh_notes()
            messagebox.showinfo("Deleted", f"Deleted {len(labels)} component(s).")

    def select_all_components(self, _event=None):
        self.search_tree.selection_set(self.search_tree.get_children())
        return "break"

    def focus_search(self):
        self.show_page("search")
        self.search_page.after_idle(lambda: self._focus_search_entry())

    def _focus_search_entry(self):
        self.search_page.focus_set()
        self.search_text_entry.focus_set()
        self.search_text_entry.selection_range(0, "end")

    def sort_components(self, column):
        items = [(self.search_tree.set(item, column), item) for item in self.search_tree.get_children("")]
        reverse = getattr(self, "_sort_descending", {}).get(column, False)
        items.sort(key=lambda pair: pair[0].casefold(), reverse=reverse)
        for index, (_value, item) in enumerate(items):
            self.search_tree.move(item, "", index)
        stripe_rows(self.search_tree)
        if not hasattr(self, "_sort_descending"):
            self._sort_descending = {}
        self._sort_descending[column] = not reverse

    def component_context_menu(self, event):
        item = self.search_tree.identify_row(event.y)
        if item and item not in self.search_tree.selection():
            self.search_tree.selection_set(item)
        menu = tk.Menu(self, tearoff=False)
        menu.add_command(label="Edit selected…   Ctrl+E", command=self.edit_selected)
        menu.add_command(label="Duplicate selected…", command=self.duplicate_selected)
        menu.add_command(label="Test selected component", command=self.test_selected_component)
        menu.add_separator()
        menu.add_command(label="Open saved photo", command=lambda: self.open_saved_attachment("photo"))
        menu.add_command(label="Open datasheet", command=lambda: self.open_saved_attachment("datasheet"))
        menu.add_separator()
        menu.add_command(label=f"Delete {len(self.search_tree.selection())} selected…   Delete", command=self.delete_selected)
        menu.tk_popup(event.x_root, event.y_root)
        menu.grab_release()
        return "break"

    def duplicate_selected(self):
        selected = self.search_tree.selection()
        if not selected:
            messagebox.showinfo("Choose a component", "Select a saved component to copy into the Add form.")
            return
        row = self.search_rows[selected[0]]
        self.category.set(row[2])
        for key, _label in FIELDS:
            self.set_entry(key, row[COMPONENT_INDEX[key]] or "")
        self.result.set("Not tested")
        self.editing_id = None
        self.save_button.config(text="Save component copy")
        self.update_guide()
        self.show_page("add")

    def test_selected_component(self):
        selected = self.search_tree.selection()
        if not selected:
            messagebox.showinfo("Choose a component", "Select a saved component first.")
            return
        item_id = self.search_rows[selected[0]][0]
        self.show_page("test")
        for label, value in self.test_item_ids.items():
            if value == item_id:
                self.saved_test_id.set(label)
                self.load_saved_for_test()
                return

    def note_context_menu(self, event):
        item = self.notes_tree.identify_row(event.y)
        if item:
            self.notes_tree.selection_set(item)
            self.load_note()
        menu = tk.Menu(self, tearoff=False)
        menu.add_command(label="Open selected note", command=self.load_note)
        menu.add_command(label="New note", command=self.new_note)
        menu.add_command(label="Delete selected note…", command=self.delete_note)
        menu.tk_popup(event.x_root, event.y_root)
        menu.grab_release()
        return "break"

    def copy_search_to_add(self):
        selected = self.search_tree.selection()
        if not selected:
            messagebox.showinfo("Choose a result", "Select a component from the results first.")
            return
        row = self.search_rows[selected[0]]
        self.category.set(row[2])
        for key, _label in FIELDS:
            self.set_entry(key, row[COMPONENT_INDEX[key]] or "")
        self.result.set(row[COMPONENT_INDEX["test_result"]] or "Not tested")
        self.update_guide()
        self.show_page("add")

    def set_entry(self, key, value):
        w = self.entries[key]
        if isinstance(w, tk.Text):
            w.delete("1.0", "end")
            w.insert("1.0", value)
        else:
            w.delete(0, "end")
            w.insert(0, value)

    def get_entry(self, key):
        w = self.entries[key]
        return w.get("1.0", "end-1c").strip() if isinstance(w, tk.Text) else w.get().strip()

    def update_guide(self, _event=None):
        cat = self.category.get().strip()
        self.guide_title.config(text=cat or "Choose a category")
        self.guide_text.config(text=GUIDES.get(cat, "Add your own category. Look closely at the shape and markings, and record what you can verify."))
        self.photo_preview.config(image="", text="No category photo\n(select your own below)")
        if hasattr(self, "add_test_guide"):
            self.add_test_guide.config(text="\n".join(TEST_GUIDES.get(cat, ("Choose a component type and identify the exact part before testing.", "No general pass reading is available."))))

    def toggle_add_test(self):
        self.update_guide()
        self.add_tabs.select(self.add_test_tab)

    def assess_add_test(self):
        reading = self.add_test_reading.get("1.0", "end-1c").strip()
        if not reading:
            messagebox.showinfo("Enter a reading", "Type your meter reading or observation first.")
            return
        status, explanation = self.evaluate_reading(self.category.get().strip(), reading)
        if status is None:
            self.add_test_status.config(text=f"{explanation} Choose Good or Bad above if you want to record a result.")
            return
        self.set_add_test_result(status, explanation)
        self.set_entry("reading", reading)

    def set_add_test_result(self, status, explanation=""):
        reading = self.add_test_reading.get("1.0", "end-1c").strip()
        self.result.set(status)
        if reading:
            self.set_entry("reading", reading)
        self.add_test_status.config(text=f"Result set to {status}. {explanation}")

    def get_test_field(self, key):
        widget = self.test_entries[key]
        return widget.get("1.0", "end-1c").strip() if isinstance(widget, tk.Text) else widget.get().strip()

    def set_test_field(self, key, value):
        widget = self.test_entries[key]
        if isinstance(widget, tk.Text):
            widget.delete("1.0", "end")
            widget.insert("1.0", value or "")
        else:
            widget.delete(0, "end")
            widget.insert(0, value or "")

    def refresh_test_list(self):
        rows = self.db.execute("SELECT id, name, category, marking FROM components ORDER BY name COLLATE NOCASE").fetchall()
        self.test_item_ids = {f"{name} | {category} | {marking or ''} [#{item_id}]": item_id for item_id, name, category, marking in rows}
        self.saved_test_box["values"] = ["New component (not saved yet)"] + list(self.test_item_ids)
        self.saved_test_id.set("New component (not saved yet)")
        self.test_record_id = None
        for key, _label in FIELDS:
            self.set_test_field(key, "")
        self.test_reading.delete("1.0", "end")

    def load_saved_for_test(self, _event=None):
        chosen = self.saved_test_id.get()
        self.test_record_id = self.test_item_ids.get(chosen)
        if not self.test_record_id:
            return
        row = self.db.execute(f"SELECT {','.join(COMPONENT_COLUMNS)} FROM components WHERE id=?", (self.test_record_id,)).fetchone()
        if not row:
            return
        vals = dict(zip(COMPONENT_COLUMNS, row))
        self.test_category.set(vals["category"] or "other")
        self.update_test_guide()
        for key, _label in FIELDS:
            self.set_test_field(key, vals.get(key, ""))
        self.test_reading.delete("1.0", "end")
        self.test_reading.insert("1.0", vals.get("reading") or "")

    def choose_guide_photo(self):
        path = filedialog.askopenfilename(title="Choose a reference photo", filetypes=[("Images", "*.png *.gif *.ppm *.pgm"), ("All files", "*.*")])
        if path:
            try:
                self.guide_image = tk.PhotoImage(file=path)
                self.photo_preview.config(image=self.guide_image, text="")
            except tk.TclError:
                messagebox.showinfo("Photo selected", "Tkinter can preview PNG/GIF/PPM/PGM images. You can still save JPG paths with the component photo field.")

    def resistor_helper(self):
        win = tk.Toplevel(self)
        win.title("Resistor colour bands")
        ttk.Label(win, text="Enter the first two digit colours, then multiplier colour.").pack(padx=12, pady=8)
        colors = ["black", "brown", "red", "orange", "yellow", "green", "blue", "violet", "grey", "white"]
        vals = {"black": 0, "brown": 1, "red": 2, "orange": 3, "yellow": 4, "green": 5, "blue": 6, "violet": 7, "grey": 8, "white": 9}
        a, b, m = (tk.StringVar(value=x) for x in ("brown", "black", "red"))
        for label, var in (("Band 1", a), ("Band 2", b), ("Multiplier", m)):
            line = ttk.Frame(win); line.pack(fill="x", padx=12, pady=3)
            ttk.Label(line, text=label, width=12).pack(side="left")
            ttk.Combobox(line, textvariable=var, values=colors, state="readonly").pack(side="left")
        out = ttk.Label(win, text="")
        out.pack(pady=6)
        def calc():
            ohms = (vals[a.get()] * 10 + vals[b.get()]) * (10 ** vals[m.get()])
            out.config(text=f"{ohms:g} Ω (tolerance band not included)")
        ttk.Button(win, text="Calculate", command=calc).pack(pady=6)

    def cap_helper(self):
        code = simpledialog.askstring("Capacitor code", "Enter a 3-digit code (example: 104):")
        if code is None:
            return
        code = code.strip()
        if len(code) != 3 or not code.isdigit():
            messagebox.showinfo("Capacitor code", "Enter three digits. This helper covers common 3-digit pF codes only.")
            return
        pf = int(code[:2]) * (10 ** int(code[2]))
        messagebox.showinfo("Capacitor code", f"{code} = {pf:g} pF = {pf / 1_000_000:g} µF (common 3-digit code convention)")

    def save(self):
        cat = self.category.get().strip()
        if not cat:
            messagebox.showerror("Missing category", "Choose or type a category.")
            return
        name = self.get_entry("name")
        if not name:
            messagebox.showerror("Missing name", "Enter a short name for this component.")
            return
        test_reading = self.add_test_reading.get("1.0", "end-1c").strip()
        if test_reading:
            self.set_entry("reading", test_reading)
        values = {key: self.get_entry(key) for key, _ in FIELDS}
        values["name"] = name
        values["category"] = cat
        try:
            quantity = int(values["quantity"] or "1")
            if quantity < 0:
                raise ValueError
        except ValueError:
            messagebox.showerror("Quantity", "Quantity must be a whole number of zero or more.")
            return
        values["quantity"] = quantity
        values["test_result"] = self.result.get()
        if self.editing_id:
            self.update_component_values(self.editing_id, values)
            saved_message = "Component updated in the local database."
            self.editing_id = None
            self.save_button.config(text="Save component")
        else:
            merged = self.insert_or_add_quantity(values)
            saved_message = (
                "The new quantity was added to the existing component."
                if merged else "Component saved in the local database."
            )
        self.db.commit()
        messagebox.showinfo("Saved", saved_message)
        self.refresh_test_list()


if __name__ == "__main__":
    App().mainloop()
