# -*- coding: utf-8 -*-
"""KomicTranslate3 - Installer unico.

Stesso file, due usi:
  * come script:  python installer/installer_exe.py [--zip FILE] [--dest DIR]
  * compilato con PyInstaller (--onefile + payload.zip embedded):
    diventa kt-3.0.2-win-setup.exe, il file di distribuzione.

Il payload (backup .zip) viene cercato in questo ordine:
  1. argomento --zip
  2. payload embedded nell'exe (sys._MEIPASS/payload.zip)
  3. pacchetto.zip accanto a script/exe
  4. lo .zip piu' recente nella cartella del programma e sottocartelle

Solo stdlib: tkinter, zipfile, subprocess, shutil.
"""

import os
import shutil
import subprocess
import sys
import urllib.request
import zipfile

APP = "KomicTranslate3"
APP_VERSION = "3.0.2"
PYTHON_MIN = (3, 11)
PYTHON_WANTED = "3.12.10"
PYTHON_URL = ("https://www.python.org/ftp/python/3.12.10/"
              "python-3.12.10-amd64.exe")
PAYLOAD_NAMES = ("payload.zip", "pacchetto.zip")
SPACE_NEEDED_GB = 10.0
# V3 usa la cartella "venv" (non ".venv") e la dipendenza pywebview.
VENV_DIRNAME = "venv"


def log(msg, sink=None):
    print(msg, flush=True)
    if sink is not None:
        try:
            sink.write(msg + "\n")
        except OSError:
            pass


def program_dir():
    """Cartella dello script o dell'exe compilato."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def embedded_payload():
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        cand = os.path.join(meipass, "payload.zip")
        if os.path.isfile(cand):
            return cand
    return None


def newest_zip(search_root):
    best, best_mtime = None, -1.0
    for dirpath, dirnames, filenames in os.walk(search_root):
        # evita venv e cache: inutili e lentissimi da scansionare
        dirnames[:] = [d for d in dirnames
                       if d not in (".venv", "venv", "__pycache__", ".git")]
        for fn in filenames:
            if fn.lower().endswith(".zip"):
                p = os.path.join(dirpath, fn)
                try:
                    m = os.path.getmtime(p)
                except OSError:
                    continue
                if m > best_mtime:
                    best, best_mtime = p, m
    return best


def resolve_payload(explicit=None):
    """(percorso, origine) oppure (None, None)."""
    if explicit:
        if os.path.isfile(explicit) and zipfile.is_zipfile(explicit):
            return os.path.abspath(explicit), "argomento --zip"
        raise SystemExit(f"ERRORE: zip non valido: {explicit}")
    emb = embedded_payload()
    if emb:
        return emb, "incluso nell'exe"
    here = program_dir()
    for name in PAYLOAD_NAMES:
        cand = os.path.join(here, name)
        if os.path.isfile(cand) and zipfile.is_zipfile(cand):
            return cand, f"pacchetto accanto all'installer ({name})"
    found = newest_zip(here)
    if found:
        return found, "piu' recente in cartella/sottocartelle"
    return None, None


def check_zip_integrity(path):
    """Ritorna (ok, dettaglio). Non estrae nulla."""
    try:
        with zipfile.ZipFile(path) as z:
            bad = z.testzip()
            if bad is not None:
                return False, f"file corrotto nello zip: {bad}"
            names = z.namelist()
    except zipfile.BadZipFile as e:
        return False, f"zip illeggibile: {e}"
    top = sorted({n.split("/")[0] for n in names if n.strip("/")})
    has_req = any(n.endswith("requirements.txt") for n in names)
    detail = f"{len(names)} file, root: {', '.join(top[:8])}"
    if not has_req:
        return False, detail + " - MANCA requirements.txt"
    return True, detail


def _candidate_pythons():
    local = os.environ.get("LocalAppData", "")
    cands = [["py", "-3.12"], ["py", "-3"], ["python"]]
    for base in (local, r"C:\Program Files", r"C:\Program Files (x86)"):
        for ver in ("Python312", "Python311"):
            if base:
                cands.append([os.path.join(base, "Programs", "Python",
                                           ver, "python.exe")]
                             if base == local else
                             [os.path.join(base, ver, "python.exe")])
    cands.append([r"C:\Python312\python.exe"])
    cands.append([r"C:\Python311\python.exe"])
    # toglie duplicati mantenendo l'ordine
    seen, uniq = set(), []
    for c in cands:
        key = tuple(c)
        if key not in seen:
            seen.add(key)
            uniq.append(c)
    return uniq


def find_system_python():
    """Trova un Python di sistema >= 3.11 con venv. Ritorna ([cmd], vers)."""
    for cmd in _candidate_pythons():
        try:
            r = subprocess.run(
                cmd + ["-c", "import sys,venv;print('%d.%d.%d'%"
                                   "sys.version_info[:3])"],
                capture_output=True, text=True, timeout=60)
        except (OSError, subprocess.TimeoutExpired):
            continue
        if r.returncode != 0:
            continue
        ver = (r.stdout or "").strip()
        try:
            tup = tuple(int(x) for x in ver.split("."))
        except ValueError:
            continue
        if len(tup) == 3 and tup[:2] >= PYTHON_MIN:
            return cmd, ver
    return None, None


def download_file(url, dest, on_log=None):
    """Scarica url in dest (stdlib). Solleva RuntimeError in caso di errore."""
    def _hook(block, block_size, total):
        if total > 0 and on_log and block % 50 == 0:
            pct = min(100, block * block_size * 100 // total)
            on_log(f"  download... {pct}%")
    if on_log:
        on_log(f"Scarico {url}")
    try:
        urllib.request.urlretrieve(url, dest, reporthook=_hook)
    except Exception as e:  # noqa: BLE001 - rete: riportata al chiamante
        raise RuntimeError(f"download fallito: {e}")
    if on_log:
        try:
            mb = os.path.getsize(dest) / 1024 ** 2
        except OSError:
            mb = -1
        on_log(f"Scaricato ({mb:.1f} MB).")


def install_python_windows(installer_exe, on_log=None):
    """Installa Python in silenzio (per-utente, niente admin)."""
    target = os.path.join(os.environ.get("LocalAppData", r"C:\Temp"),
                          "Programs", "Python", "Python312")
    cmd = [installer_exe, "/quiet", "InstallAllUsers=0",
           f'TargetDir={target}', "PrependPath=1", "Include_pip=1",
           "Include_test=0"]
    if on_log:
        on_log("Installo Python 3.12 (silenzioso, qualche minuto)...")
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise RuntimeError(f"setup Python non avviato o timeout: {e}")
    if r.returncode != 0:
        tail = ((r.stdout or "") + "\n" + (r.stderr or ""))[-1000:]
        raise RuntimeError(f"setup Python fallito (exit {r.returncode}):\n"
                           f"{tail}")
    if on_log:
        on_log("Setup Python terminato.")


def ensure_system_python(on_log=None, ask_yes_no=None):
    """(cmd, vers) con Python >= 3.11, scaricandolo se serve.

    ask_yes_no(domanda) -> bool: chiede all'utente (GUI o console).
    Con ask_yes_no=None si procede in automatico (modalita' --yes).
    """
    cmd, ver = find_system_python()
    if cmd:
        return cmd, ver
    q = ("Python 3.11/3.12 a 64 bit non trovato.\n"
         f"Scarico e installo Python {PYTHON_WANTED} da python.org?\n"
         "(installazione per-utente, ~15 MB di download)")
    if on_log:
        on_log("Python >= 3.11 non trovato nel sistema.")
    if ask_yes_no is not None and not ask_yes_no(q):
        return None, None
    tmp = os.path.join(os.environ.get("TEMP", os.path.expanduser("~")),
                       f"python-{PYTHON_WANTED}-amd64.exe")
    try:
        download_file(PYTHON_URL, tmp, on_log)
        install_python_windows(tmp, on_log)
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass
    cmd, ver = find_system_python()
    if cmd and on_log:
        on_log(f"Python pronto: {ver}")
    return cmd, ver


def disk_free_gb(path):
    try:
        anchor = os.path.abspath(path)
        while anchor and not os.path.exists(anchor):
            anchor = os.path.dirname(anchor)
        return shutil.disk_usage(anchor or os.sep).free / (1024 ** 3)
    except OSError:
        return -1.0


def check_vcredist():
    if sys.platform != "win32":
        return True
    try:
        import winreg as wr
    except ImportError:
        return False
    for flag in (0, getattr(wr, "KEY_WOW64_64KEY", 0)):
        for path in (r"SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x64",
                     r"SOFTWARE\WOW6432Node\Microsoft\VisualStudio\14.0"
                     r"\VC\Runtimes\x64"):
            try:
                with wr.OpenKey(wr.HKEY_LOCAL_MACHINE, path, 0,
                                wr.KEY_READ | flag) as k:
                    if wr.QueryValueEx(k, "Installed")[0] == 1:
                        return True
            except OSError:
                continue
    return False


def check_webview2():
    if sys.platform != "win32":
        return True
    try:
        import winreg as wr
    except ImportError:
        return False
    key = (r"SOFTWARE\Microsoft\EdgeUpdate\ClientState"
           r"\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}")
    for root in (wr.HKEY_LOCAL_MACHINE, wr.HKEY_CURRENT_USER):
        for flag in (0, getattr(wr, "KEY_WOW64_64KEY", 0),
                     getattr(wr, "KEY_WOW64_32KEY", 0)):
            try:
                with wr.OpenKey(root, key, 0, wr.KEY_READ | flag) as k:
                    if wr.QueryValueEx(k, "pv")[0]:
                        return True
            except OSError:
                continue
    return False


def check_nvidia():
    smi = shutil.which("nvidia-smi")
    if not smi and sys.platform == "win32":
        cand = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"),
                             "System32", "nvidia-smi.exe")
        if os.path.isfile(cand):
            smi = cand
    if not smi:
        return False
    try:
        r = subprocess.run([smi, "-L"], capture_output=True, text=True,
                           timeout=30)
        return r.returncode == 0 and "GPU" in (r.stdout or "").upper()
    except (OSError, subprocess.TimeoutExpired):
        return False


def total_ram_gb():
    """RAM totale in GB (Windows via ctypes), -1 se non rilevabile."""
    if sys.platform != "win32":
        return -1.0
    try:
        import ctypes

        class _MS(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong),
                        ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong),
                        ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong),
                        ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong),
                        ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]

        st = _MS()
        st.dwLength = ctypes.sizeof(_MS)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
            return -1.0
        return st.ullTotalPhys / (1024 ** 3)
    except Exception:
        return -1.0


def find_logo():
    """logo.png per tkinter (niente jpg: Tk non li legge)."""
    here = program_dir()
    cands = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        cands.append(os.path.join(meipass, "logo.png"))
    cands += [os.path.join(here, "installer", "logo.png"),
              os.path.join(here, "logo.png")]
    for p in cands:
        if os.path.isfile(p):
            return p
    return None


def requirement_rows():
    """[(requisito, minimo, consigliato, questo_pc)]."""
    import platform
    pybase, ver = find_system_python()
    ram = total_ram_gb()
    disk = disk_free_gb("C:")
    return [
        ("Sistema operativo", "Windows 10 64-bit", "Windows 11 64-bit",
         f"{platform.system()} {platform.release()}".strip()),
        ("Python", "3.11 a 64 bit", "3.12.x a 64 bit",
         ver if pybase else "assente (verra' installato)"),
        ("RAM", "8 GB", "16 GB",
         f"{ram:.0f} GB" if ram > 0 else "n/d"),
        ("Spazio disco", "10 GB liberi", "20 GB liberi",
         f"{disk:.1f} GB liberi" if disk >= 0 else "n/d"),
        ("GPU", "CPU (OCR piu' lento)", "NVIDIA con CUDA",
         "NVIDIA rilevata" if check_nvidia() else "solo CPU"),
        ("VC++ Redist", "2015-2022 x64", "2015-2022 x64",
         "presente" if check_vcredist() else "ASSENTE (avviso)"),
        ("WebView2", "solo per browser", "solo per browser",
         "presente" if check_webview2() else "ASSENTE (avviso)"),
        ("Internet", "si' (pip + modelli)", "si'", "richiesta"),
    ]


def run_step(cmd, cwd=None, timeout=3600, tail_len=2000):
    try:
        r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True,
                           timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise RuntimeError(f"comando non avviato o timeout: {e}")
    if r.returncode != 0:
        tail = ((r.stdout or "") + "\n" + (r.stderr or ""))[-tail_len:]
        raise RuntimeError(f"exit {r.returncode}:\n{tail}")
    return r


def safe_extract(zpath, dest):
    with zipfile.ZipFile(zpath) as z:
        for m in z.namelist():
            norm = m.replace("\\", "/")
            if norm.startswith("/") or ".." in norm.split("/"):
                raise RuntimeError(f"zip non sicuro: {m!r}")
        z.extractall(dest)


def venv_python(venv_dir):
    cand = os.path.join(venv_dir, "Scripts", "python.exe")
    if os.path.isfile(cand):
        return cand
    cand = os.path.join(venv_dir, "bin", "python")
    if os.path.isfile(cand):
        return cand
    raise RuntimeError(f"interprete venv non creato in {venv_dir}")


def detect_nvidia_gpu():
    """Nome GPU NVIDIA via nvidia-smi, o None (subprocess, timeout corto)."""
    try:
        r = subprocess.run(
            ["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"],
            capture_output=True, text=True, timeout=5,
        )
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout.strip().splitlines()[0].strip()
    except Exception:
        pass
    return None


def do_install(payload, dest, pybase, on_log=None, on_progress=None):
    """Esegue l'installazione. Solleva RuntimeError in caso di errore."""
    def emit(msg, pct=None):
        log(msg)
        if on_log:
            on_log(msg)
        if pct is not None and on_progress:
            on_progress(pct)

    dest = os.path.abspath(dest)
    venv_dir = os.path.join(dest, VENV_DIRNAME)
    os.makedirs(dest, exist_ok=True)
    log_path = os.path.join(dest, "install.log")

    def emit2(msg, pct=None):
        emit(msg, pct)
        try:
            with open(log_path, "a", encoding="utf-8") as f:
                f.write(msg + "\n")
        except OSError:
            pass

    emit2(f"Payload: {payload}", 2)
    ok, detail = check_zip_integrity(payload)
    if not ok:
        raise RuntimeError(f"payload non valido: {detail}")
    emit2(f"Payload integro ({detail})", 5)

    emit2("Estrazione in corso...", 10)
    safe_extract(payload, dest)
    req = os.path.join(dest, "requirements.txt")
    if not os.path.isfile(req):
        raise RuntimeError("requirements.txt assente dopo l'estrazione: "
                           "zip non valido per KomicTranslate3.")
    emit2("Estrazione completata.", 25)

    emit2(f"Creazione {VENV_DIRNAME} (puo' durare minuti)...", 30)
    run_step(pybase + ["-m", "venv", venv_dir], timeout=600)
    vpy = venv_python(venv_dir)
    emit2(f"{VENV_DIRNAME} pronto: {vpy}", 40)

    emit2("Aggiorno pip...", 45)
    run_step([vpy, "-m", "pip", "install", "--upgrade", "pip", "wheel"],
             timeout=600)
    emit2("Installo requirements (10-30 min, non chiudere)...", 50)
    run_step([vpy, "-m", "pip", "install", "-r", req], cwd=dest,
             timeout=3600)

    # NB (17-11-2026): l'OCR locale non ha variante GPU (gira su onnxruntime
    # CPU); detection e inpainting usano torch, la cui build CUDA arriva da
    # requirements.txt.

    emit2("Dipendenze installate.", 80)

    emit2(f"Verifica ambiente {VENV_DIRNAME}...", 85)
    results = verify_install(dest)
    failed = [name for name, ok_, _det in results if not ok_]
    for name, ok_, det in results:
        emit2(f"  [{'OK' if ok_ else 'FAIL'}] {name}: {det}")
    if failed:
        raise RuntimeError("verifica fallita: " + ", ".join(failed))

    launcher = os.path.join(dest, "avvia.exe")
    if os.path.isfile(launcher):
        emit2("Launcher pronto: avvia.exe (doppio click per avviare).", 95)
    else:
        emit2("WARN: avvia.exe non trovato nel payload; avvio manuale: "
              + os.path.join(dest, VENV_DIRNAME, "Scripts", "python.exe")
              + " comic.py", 95)
    emit2(f"INSTALLAZIONE COMPLETATA in {dest}", 100)
    return dest


def verify_install(dest):
    """Verifica un'installazione. Ritorna [(nome, ok, dettaglio)]."""
    out = []
    venv_dir = os.path.join(dest, VENV_DIRNAME)
    try:
        vpy = venv_python(venv_dir)
        out.append((f"{VENV_DIRNAME} presente", True, vpy))
    except RuntimeError as e:
        return [(f"{VENV_DIRNAME} presente", False, str(e))]
    try:
        r = run_step([vpy, "-c",
                      "import sys;print('%d.%d.%d'%sys.version_info[:3])"],
                     timeout=60)
        ver = r.stdout.strip()
        tup = tuple(int(x) for x in ver.split("."))
        out.append((f"python {VENV_DIRNAME}", tup[:2] >= PYTHON_MIN,
                    ver + (" (richiesto >= 3.11)" if tup[:2] < PYTHON_MIN
                           else "")))
    except (RuntimeError, ValueError) as e:
        out.append((f"python {VENV_DIRNAME}", False, str(e)[:300]))
        return out
    try:
        run_step([vpy, "-c", "import PySide6, PIL, numpy, cv2, webview"],
                 cwd=dest, timeout=180)
        out.append(("import base (PySide6/PIL/numpy/cv2/webview)", True, "ok"))
    except RuntimeError as e:
        out.append(("import base (PySide6/PIL/numpy/cv2/webview)", False,
                    str(e)[-300:]))
    try:
        r = run_step([vpy, "-c", "import onnxruntime;"
                      "print(onnxruntime.__version__)"],
                     cwd=dest, timeout=120)
        out.append(("onnxruntime (OCR)", True, "versione " + r.stdout.strip()))
    except RuntimeError as e:
        out.append(("onnxruntime (OCR)", False, str(e)[-300:]))
    try:
        run_step([vpy, "-c", "import py7zr"], cwd=dest, timeout=120)
        out.append(("supporto .7z (py7zr)", True, "ok"))
    except RuntimeError as e:
        out.append(("supporto .7z (py7zr)", False, str(e)[-300:]))
    comic = os.path.join(dest, "comic.py")
    if os.path.isfile(comic):
        try:
            run_step([vpy, "-m", "py_compile", comic], timeout=120)
            out.append(("comic.py compila", True, "ok"))
        except RuntimeError as e:
            out.append(("comic.py compila", False, str(e)[-300:]))
    else:
        out.append(("comic.py presente", False, "file assente"))
    return out


def self_test():
    """Controllo rapido dell'exe: payload integro + report ambiente."""
    print(f"=== {APP} Setup - self-test ===")
    payload, origin = resolve_payload()
    if not payload:
        print("FAIL: nessun payload trovato")
        return 1
    print(f"payload ({origin}): {payload}")
    try:
        size_mb = os.path.getsize(payload) / 1024 ** 2
    except OSError:
        size_mb = -1
    print(f"dimensione: {size_mb:.1f} MB")
    ok, detail = check_zip_integrity(payload)
    print(f"integrita': {'OK' if ok else 'FAIL'} ({detail})")
    try:
        with zipfile.ZipFile(payload) as z:
            names = set(z.namelist())
        print("launcher avvia.exe nel payload: "
              + ("si" if "avvia.exe" in names else "NO"))
        print("icona KT3 nel payload: "
              + ("si" if any(n.endswith("resources/icons/icon.ico")
                             for n in names) else "no"))
    except zipfile.BadZipFile:
        pass
    pybase, ver = find_system_python()
    print(f"python sistema: {ver if pybase else 'NON TROVATO (serve 3.11+)'}")
    print(f"VC++ Redist: {'ok' if check_vcredist() else 'ASSENTE (avviso)'}")
    print(f"WebView2: {'ok' if check_webview2() else 'ASSENTE (avviso)'}")
    print(f"GPU NVIDIA: {'si' if check_nvidia() else 'no (verra usata CPU)'}")
    print(f"disco C: {disk_free_gb('C:'):.1f} GB liberi")
    print("=== self-test: " + ("OK" if ok else "FAIL") + " ===")
    return 0 if ok else 1


def gui_install(payload, origin):
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk
    import threading

    rows = requirement_rows()

    root = tk.Tk()
    root.title(f"{APP} - Setup")
    root.resizable(False, False)
    frm = ttk.Frame(root, padding=14)
    frm.pack(fill="both", expand=True)

    logo = find_logo()
    img = None
    if logo:
        try:
            img = tk.PhotoImage(file=logo)
            # Logo dimezzato (50%) nella schermata di installazione.
            img = img.subsample(2, 2)
        except tk.TclError:
            img = None
    if img:
        ttk.Label(frm, image=img).pack()
    ttk.Label(frm, text=f"{APP} - Installazione",
              font=("", 14, "bold")).pack(pady=(8, 2))
    if payload:
        ttk.Label(frm, text=f"Backup: {os.path.basename(payload)} "
                            f"({origin})").pack()
    else:
        ttk.Label(frm, text="Backup: da scegliere...").pack()

    ttk.Label(frm, text="Requisiti minimi e consigliati:",
              font=("", 10, "bold")).pack(pady=(10, 4))
    tree = ttk.Treeview(frm, columns=("min", "rec", "pc"), height=8)
    tree.heading("#0", text="Requisito")
    tree.heading("min", text="Minimo")
    tree.heading("rec", text="Consigliato")
    tree.heading("pc", text="Questo PC")
    tree.column("#0", width=130)
    tree.column("min", width=150)
    tree.column("rec", width=150)
    tree.column("pc", width=190)
    for name, mn, rec, pc in rows:
        tree.insert("", "end", text=name, values=(mn, rec, pc))
    tree.pack()

    state = {"rc": 1}

    def on_cancel():
        state["rc"] = 1
        root.destroy()

    def on_install():
        pload = payload
        if pload is None:
            pload = filedialog.askopenfilename(
                title="Seleziona backup .zip",
                filetypes=[("Archivi ZIP", "*.zip")])
            if not pload:
                return
        dest = filedialog.askdirectory(
            title=f"{APP} - scegli cartella di destinazione")
        if not dest:
            return
        pybase, ver = ensure_system_python(
            ask_yes_no=lambda q: messagebox.askyesno(
                f"{APP} - Python mancante",
                q + "\n\nNOTA: Python 3.8.12 NON e' compatibile "
                "(serve >= 3.11)."))
        if not pybase:
            messagebox.showerror(
                "Python mancante",
                "Installazione annullata: senza Python 3.11/3.12 il "
                f"{VENV_DIRNAME} non puo' essere creato.")
            return
        summary = (f"Backup: {os.path.basename(pload)}\n"
                   f"Destinazione: {dest}\nPython: {ver}\n\nProcedo?")
        if not messagebox.askyesno(f"{APP} - riepilogo", summary):
            return

        # Rilevamento GPU (nvidia-smi, timeout 5s): solo per il log — la GPU
        # per detection e inpainting arriva dalla build torch di
        # requirements.txt, senza varianti da chiedere all'utente.
        gpu_name = None
        on_log_pending = []
        try:
            gpu_name = detect_nvidia_gpu()
        except Exception:
            gpu_name = None
        if gpu_name:
            on_log_pending.append(
                f"GPU NVIDIA rilevata: {gpu_name} (usata da detection e "
                "inpainting se 'Use GPU' e' attivo)")
        else:
            on_log_pending.append("Nessuna GPU NVIDIA rilevata.")

        win = tk.Toplevel(root)
        win.title(f"{APP} - installazione in corso...")
        win.geometry("560x380")
        bar = ttk.Progressbar(win, mode="determinate", maximum=100)
        bar.pack(fill="x", padx=10, pady=10)
        txt = tk.Text(win, state="disabled", wrap="word")
        txt.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        def on_log(msg):
            def _w():
                txt.configure(state="normal")
                txt.insert("end", msg + "\n")
                txt.see("end")
                txt.configure(state="disabled")
            win.after(0, _w)

        def on_progress(pct):
            win.after(0, lambda: bar.configure(value=pct))

        result = {}

        def worker():
            try:
                for _m in on_log_pending:
                    on_log(_m)
                do_install(pload, dest, pybase, on_log, on_progress)
                result["ok"] = True
            except Exception as e:  # noqa: BLE001 - mostrato all'utente
                on_log(f"ERRORE: {e}")
                result["ok"] = False
                result["err"] = str(e)

        def poll():
            if "ok" not in result:
                win.after(200, poll)
                return
            if result["ok"]:
                messagebox.showinfo("Completato",
                                    f"{APP} installato in:\n{dest}\n"
                                    "Avvialo con avvia.exe")
                state["rc"] = 0
            else:
                messagebox.showerror("Installazione fallita",
                                     result.get("err", "?")[:1500])
                state["rc"] = 1
            root.destroy()

        threading.Thread(target=worker, daemon=True).start()
        win.after(200, poll)

    btns = ttk.Frame(frm)
    btns.pack(pady=(12, 0))
    ttk.Button(btns, text="Annulla", command=on_cancel).pack(side="left",
                                                             padx=5)
    ttk.Button(btns, text="Installa", command=on_install).pack(side="left",
                                                               padx=5)
    root.mainloop()
    return state["rc"]


def cli_install(payload, dest, assume_yes):
    if payload is None:
        print("ERRORE: nessun payload trovato (usa --zip).")
        return 1
    if not dest:
        print("ERRORE: indica --dest.")
        return 1
    if assume_yes:
        ask = None  # automatico: scarica/installa senza chiedere
    else:
        def ask(q):
            print(q)
            ans = input("Procedo? [S/N] ").strip().lower()
            return ans in ("s", "si", "sì", "y", "yes")
    pybase, ver = ensure_system_python(on_log=print, ask_yes_no=ask)
    if not pybase:
        print("ERRORE: serve Python 64-bit >= 3.11 (3.8.12 non compatibile).")
        return 1
    print(f"Payload : {payload}")
    print(f"Dest    : {dest}")
    print(f"Python  : {ver}")
    if not assume_yes:
        ans = input("Procedo? [S/N] ").strip().lower()
        if ans not in ("s", "si", "sì", "y", "yes"):
            print("Annullato.")
            return 0
    try:
        do_install(payload, dest, pybase)
    except RuntimeError as e:
        print(f"INSTALLAZIONE FALLITA: {e}")
        return 1
    return 0


def print_help():
    print("Uso:")
    print("  installer_exe.py [--zip FILE] [--dest DIR] [--yes] [--no-gui]")
    print("  installer_exe.py --self-test   (controllo payload, non installa)")
    print("Senza argomenti: interfaccia grafica guidata.")


def main(argv=None):
    args = list(argv or sys.argv[1:])
    if "--help" in args or "-h" in args or "/?" in args:
        print_help()
        return 0
    if "--self-test" in args:
        return self_test()
    explicit = None
    dest = None
    assume_yes = "--yes" in args
    no_gui = "--no-gui" in args
    for i, a in enumerate(args):
        if a == "--zip" and i + 1 < len(args):
            explicit = args[i + 1]
        if a == "--dest" and i + 1 < len(args):
            dest = args[i + 1]
    try:
        payload, origin = resolve_payload(explicit)
    except SystemExit as e:
        print(e)
        return 1
    if no_gui or dest:
        return cli_install(payload, dest, assume_yes)
    try:
        return gui_install(payload, origin)
    except ImportError:
        print("tkinter non disponibile, passo a riga di comando.")
        return cli_install(payload, dest or os.path.join(
            os.path.expanduser("~"), APP), assume_yes)


if __name__ == "__main__":
    sys.exit(main())
