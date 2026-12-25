"""Sistem Absensi Mahasiswa: tampilan modern (menu samping + dashboard)."""
import csv
import tkinter as tk
from datetime import date
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageTk

from database import STATUS, Database, cek_tanggal
from qr_utils import Pemindai, buat_qr

GELAP, BIRU, LATAR, PUTIH, TEKS = "#1e293b", "#2563eb", "#f1f5f9", "#ffffff", "#0f172a"
WARNA = {"Hadir": "#16a34a", "Izin": "#d97706", "Sakit": "#7c3aed", "Alfa": "#dc2626"}
FONT = ("Segoe UI", 10)
KOLOM_MHS = ("NIM", "Nama", "Kelas")


def tombol(induk, teks, aksi, warna=BIRU):
    # Label sebagai tombol, supaya warnanya juga tampil di macOS
    b = tk.Label(induk, text=teks, bg=warna, fg=PUTIH, font=(*FONT, "bold"),
                 padx=14, pady=7, cursor="hand2")
    b.pack(side="left", padx=4)
    b.bind("<Button-1>", lambda e: aksi())
    return b


def isian(induk, label, awal="", lebar=14):
    kotak = tk.Frame(induk, bg=PUTIH)
    kotak.pack(side="left", padx=4)
    tk.Label(kotak, text=label, bg=PUTIH, fg="#64748b", font=FONT).pack(anchor="w")
    var = tk.StringVar(value=awal)
    ttk.Entry(kotak, textvariable=var, width=lebar, font=FONT).pack(ipady=3)
    return var


def panel(induk):
    f = tk.Frame(induk, bg=PUTIH, padx=10, pady=10)
    f.pack(fill="x", pady=(0, 10))
    return f


def buat_tabel(induk, kolom):
    t = ttk.Treeview(induk, columns=kolom, show="headings")
    for k in kolom:
        t.heading(k, text=k)
        t.column(k, width=80, anchor="w")
    t.tag_configure("genap", background="#f8fafc")
    t.pack(fill="both", expand=True)
    return t


def isi_tabel(t, baris):
    t.delete(*t.get_children())
    for i, b in enumerate(baris):
        t.insert("", "end", values=b, tags=("genap",) if i % 2 else ())


class Aplikasi(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Sistem Absensi Mahasiswa")
        self.geometry("1100x680")
        self.minsize(950, 600)
        self.configure(bg=LATAR)
        self.db, self.pemindai, self.job = Database(), Pemindai(), None
        self.aktif = "Dashboard"

        gaya = ttk.Style(self)
        gaya.theme_use("clam")
        gaya.configure("Treeview", rowheight=30, font=FONT, borderwidth=0)
        gaya.configure("Treeview.Heading", font=(*FONT, "bold"), background="#e2e8f0",
                       padding=8, relief="flat")
        gaya.map("Treeview", background=[("selected", BIRU)], foreground=[("selected", PUTIH)])

        samping = tk.Frame(self, bg=GELAP, width=200)
        samping.pack(side="left", fill="y")
        samping.pack_propagate(False)
        tk.Label(samping, text="ABSENSI\nMahasiswa", bg=GELAP, fg=PUTIH,
                 font=("Segoe UI", 16, "bold"), pady=25).pack(fill="x")

        utama = tk.Frame(self, bg=LATAR, padx=20, pady=15)
        utama.pack(side="left", fill="both", expand=True)
        self.judul = tk.Label(utama, bg=LATAR, fg=TEKS, font=("Segoe UI", 20, "bold"))
        self.judul.pack(anchor="w", pady=(0, 12))
        area = tk.Frame(utama, bg=LATAR)
        area.pack(fill="both", expand=True)
        area.rowconfigure(0, weight=1)
        area.columnconfigure(0, weight=1)

        self.laman, self.nav = {}, {}
        for nama, bangun in (("Dashboard", self.hal_dashboard), ("Mahasiswa", self.hal_mahasiswa),
                             ("Absensi", self.hal_absensi), ("Riwayat", self.hal_riwayat),
                             ("Rekap", self.hal_rekap), ("Scan QR", self.hal_scan)):
            f = tk.Frame(area, bg=LATAR)
            f.grid(row=0, column=0, sticky="nsew")
            self.laman[nama] = f
            m = tk.Label(samping, text=nama, bg=GELAP, fg=PUTIH, font=("Segoe UI", 11),
                         anchor="w", padx=25, pady=11, cursor="hand2")
            m.pack(fill="x")
            m.bind("<Button-1>", lambda e, n=nama: self.buka(n))
            self.nav[nama] = m
            bangun(f)

        self.protocol("WM_DELETE_WINDOW", self.tutup)
        self.buka("Dashboard")

    def report_callback_exception(self, jenis, nilai, jejak):
        messagebox.showerror("Kesalahan", str(nilai))

    def buka(self, nama):
        if nama != "Scan QR":
            self.stop_scan()
        self.aktif = nama
        self.judul.config(text=nama)
        for n, m in self.nav.items():
            m.config(bg=BIRU if n == nama else GELAP)
        self.laman[nama].tkraise()
        muat = {"Dashboard": self.muat_dashboard, "Mahasiswa": self.muat_mahasiswa,
                "Absensi": self.muat_absensi, "Riwayat": self.muat_riwayat,
                "Rekap": self.muat_rekap}.get(nama)
        if muat:
            muat()

    def terpilih(self, t):
        nims = [t.set(i, "NIM") for i in t.selection()]
        if not nims:
            raise ValueError("Pilih mahasiswa di tabel dulu")
        return nims

    # ---------- Dashboard ----------
    def hal_dashboard(self, f):
        baris = tk.Frame(f, bg=LATAR)
        baris.pack(fill="x", pady=(0, 12))
        self.kartu = {}
        for i, (nama, warna) in enumerate({"Mahasiswa": BIRU, **WARNA}.items()):
            baris.columnconfigure(i, weight=1, uniform="kartu")
            k = tk.Frame(baris, bg=warna, padx=15, pady=12)
            k.grid(row=0, column=i, sticky="ew", padx=4)
            teks = nama if nama == "Mahasiswa" else f"{nama} hari ini"
            tk.Label(k, text=teks, bg=warna, fg=PUTIH, font=FONT).pack(anchor="w")
            self.kartu[nama] = tk.Label(k, bg=warna, fg=PUTIH, font=("Segoe UI", 26, "bold"))
            self.kartu[nama].pack(anchor="w")
        tk.Label(f, text="Absensi hari ini", bg=LATAR, fg=TEKS,
                 font=(*FONT, "bold")).pack(anchor="w", pady=(0, 5))
        self.t_hari = buat_tabel(f, (*KOLOM_MHS, "Status"))

    def muat_dashboard(self):
        hari = date.today().isoformat()
        rows = self.db.riwayat(hari, hari)
        self.kartu["Mahasiswa"].config(text=len(self.db.mahasiswa()))
        for s in STATUS:
            self.kartu[s].config(text=sum(r[4] == s for r in rows))
        isi_tabel(self.t_hari, [r[1:] for r in rows])

    # ---------- Mahasiswa ----------
    def hal_mahasiswa(self, f):
        p = panel(f)
        self.nim = isian(p, "NIM")
        self.nama = isian(p, "Nama", lebar=25)
        self.kelas = isian(p, "Kelas", lebar=10)
        tombol(p, "+ Tambah", self.tambah)
        p = panel(f)
        self.cari = isian(p, "Cari NIM / Nama", lebar=30)
        self.cari.trace_add("write", lambda *a: self.muat_mahasiswa())
        tombol(p, "Buat QR", self.qr)
        tombol(p, "Hapus", self.hapus, WARNA["Alfa"])
        self.t_mhs = buat_tabel(f, KOLOM_MHS)

    def muat_mahasiswa(self):
        isi_tabel(self.t_mhs, self.db.mahasiswa(self.cari.get()))

    def tambah(self):
        self.db.tambah(self.nim.get(), self.nama.get(), self.kelas.get())
        for v in (self.nim, self.nama, self.kelas):
            v.set("")
        self.muat_mahasiswa()

    def hapus(self):
        nims = self.terpilih(self.t_mhs)
        if messagebox.askyesno("Hapus", f"Hapus {len(nims)} mahasiswa beserta riwayatnya?"):
            for nim in nims:
                self.db.hapus(nim)
            self.muat_mahasiswa()

    def qr(self):
        paths = [buat_qr(n) for n in self.terpilih(self.t_mhs)]
        messagebox.showinfo("QR", f"QR disimpan di:\n{paths[0].parent}")

    # ---------- Absensi ----------
    def hal_absensi(self, f):
        p = panel(f)
        self.tgl = isian(p, "Tanggal (YYYY-MM-DD)", date.today().isoformat(), 20)
        tombol(p, "Tampilkan", self.muat_absensi, GELAP)
        for s in STATUS:
            tombol(p, s, lambda s=s: self.set_status(s), WARNA[s])
        self.t_absen = buat_tabel(f, (*KOLOM_MHS, "Status"))

    def muat_absensi(self):
        tgl = cek_tanggal(self.tgl.get())
        status = self.db.status_tanggal(tgl)
        self.tgl_tampil = tgl
        isi_tabel(self.t_absen, [(*m, status.get(m[0], "-")) for m in self.db.mahasiswa()])

    def set_status(self, status):
        nims = self.terpilih(self.t_absen)
        if cek_tanggal(self.tgl.get()) != self.tgl_tampil:
            raise ValueError("Tanggal diubah. Klik Tampilkan dulu")
        for nim in nims:
            self.db.absen(nim, self.tgl_tampil, status)
        self.muat_absensi()

    # ---------- Riwayat & Rekap ----------
    def laporan(self, f, nama, kolom, ambil):
        p = panel(f)
        awal = isian(p, "Dari tanggal")
        akhir = isian(p, "Sampai tanggal")

        def muat():
            isi_tabel(tabel, ambil(awal.get(), akhir.get()))

        def ekspor():
            baris = ambil(awal.get(), akhir.get())
            path = filedialog.asksaveasfilename(
                defaultextension=".csv", initialfile=f"{nama}.csv", filetypes=[("CSV", "*.csv")])
            if path:
                with open(path, "w", newline="", encoding="utf-8-sig") as berkas:
                    w = csv.writer(berkas, delimiter=";")
                    w.writerow(kolom)
                    w.writerows(baris)
                messagebox.showinfo("Ekspor", "CSV berhasil disimpan")

        tombol(p, "Filter", muat)
        tombol(p, "Ekspor CSV", ekspor, WARNA["Hadir"])
        tabel = buat_tabel(f, kolom)
        return muat

    def hal_riwayat(self, f):
        self.muat_riwayat = self.laporan(
            f, "riwayat", ("Tanggal", *KOLOM_MHS, "Status"), self.db.riwayat)

    def hal_rekap(self, f):
        self.muat_rekap = self.laporan(
            f, "rekap", (*KOLOM_MHS, *STATUS, "Persentase"), self.db.rekap)

    # ---------- Scan QR ----------
    def hal_scan(self, f):
        p = panel(f)
        tombol(p, "Mulai Kamera", self.mulai_scan, WARNA["Hadir"])
        tombol(p, "Berhenti", self.stop_scan, WARNA["Alfa"])
        self.info = tk.Label(f, text="Kamera mati", bg=LATAR, fg=TEKS, font=("Segoe UI", 14, "bold"))
        self.info.pack(pady=5)
        self.layar = tk.Label(f, bg=LATAR)
        self.layar.pack()

    def mulai_scan(self):
        if self.job:
            return
        self.pemindai.mulai()
        self.info.config(text="Arahkan QR ke kamera", fg=TEKS)
        self.putar()

    def putar(self):
        frame, kode = self.pemindai.baca()
        if frame is not None:
            gambar = Image.fromarray(frame)
            gambar.thumbnail((640, 420))
            self.foto = ImageTk.PhotoImage(gambar)
            self.layar.config(image=self.foto)
        if kode:
            m = self.db.cari_nim(kode)
            if m:
                self.db.absen(m[0], date.today().isoformat(), "Hadir")
                self.info.config(text=f"HADIR: {m[1]} ({m[0]})", fg=WARNA["Hadir"])
                self.bell()
            else:
                self.info.config(text="QR tidak terdaftar", fg=WARNA["Alfa"])
        self.job = self.after(30, self.putar)

    def stop_scan(self):
        if self.job:
            self.after_cancel(self.job)
            self.job = None
            self.pemindai.berhenti()
            self.layar.config(image="")
            self.info.config(text="Kamera mati", fg=TEKS)

    def tutup(self):
        self.stop_scan()
        self.destroy()


if __name__ == "__main__":
    Aplikasi().mainloop()
