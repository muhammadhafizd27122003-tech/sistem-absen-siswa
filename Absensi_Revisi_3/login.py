"""Login dosen. Kata sandi disimpan dalam bentuk hash di akun.json."""
import hashlib
import hmac
import json
import os
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

BERKAS = Path(__file__).with_name("akun.json")


def _hash(sandi, garam):
    return hashlib.pbkdf2_hmac("sha256", sandi.encode(), bytes.fromhex(garam), 600_000).hex()


def buat_akun(nama, sandi):
    nama = nama.strip()
    if not nama:
        raise ValueError("Username wajib diisi")
    if len(sandi) < 6:
        raise ValueError("Kata sandi minimal 6 karakter")
    garam = os.urandom(16).hex()
    akun = {"nama": nama, "garam": garam, "hash": _hash(sandi, garam)}
    BERKAS.write_text(json.dumps(akun), encoding="utf-8")


def cek_login(nama, sandi):
    akun = json.loads(BERKAS.read_text(encoding="utf-8"))
    cocok = hmac.compare_digest(akun["hash"], _hash(sandi, akun["garam"]))
    return cocok and nama.strip() == akun["nama"]


class JendelaLogin(tk.Tk):
    def __init__(self):
        super().__init__()
        self.hasil = None
        self.baru = not BERKAS.exists()  # pertama kali: buat akun dulu
        judul = "Buat Akun Dosen" if self.baru else "Login Dosen"
        self.title(judul)
        self.resizable(False, False)
        self.configure(bg="#ffffff", padx=40, pady=25)

        tk.Label(self, text=judul, bg="#ffffff", fg="#0f172a",
                 font=("Segoe UI", 16, "bold")).pack(pady=(0, 15))
        self.nama = self.kotak("Username")
        self.sandi = self.kotak("Kata sandi", "•")
        if self.baru:
            self.ulang = self.kotak("Ulangi kata sandi", "•")
        tk.Button(self, text="Simpan" if self.baru else "Masuk", command=self.kirim,
                  bg="#2563eb", fg="#ffffff", font=("Segoe UI", 10, "bold"),
                  relief="flat", pady=6).pack(fill="x", pady=(15, 0))
        self.bind("<Return>", lambda e: self.kirim())
        self.nama.focus_set()

    def kotak(self, label, sembunyi=""):
        tk.Label(self, text=label, bg="#ffffff", fg="#64748b").pack(anchor="w", pady=(6, 0))
        e = ttk.Entry(self, width=30, show=sembunyi)
        e.pack(ipady=3)
        return e

    def kirim(self):
        nama, sandi = self.nama.get().strip(), self.sandi.get()
        try:
            if self.baru:
                if sandi != self.ulang.get():
                    raise ValueError("Ulangan kata sandi tidak sama")
                buat_akun(nama, sandi)
            elif not cek_login(nama, sandi):
                self.sandi.delete(0, "end")
                raise ValueError("Username atau kata sandi salah")
        except (ValueError, KeyError, OSError) as e:
            messagebox.showerror("Login", str(e), parent=self)
            return
        self.hasil = nama
        self.destroy()


def login():
    """Tampilkan jendela login. Hasilnya username, atau None jika ditutup."""
    jendela = JendelaLogin()
    jendela.mainloop()
    return jendela.hasil
