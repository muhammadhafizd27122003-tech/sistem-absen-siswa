"""Sistem Absensi Mahasiswa: tampilan modern (menu samping + dashboard)."""
import csv
import time
import tkinter as tk
from datetime import date, timedelta
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageOps, ImageTk

from database import STATUS, Database, cek_tanggal
from login import buat_akun, login
from qr_utils import Pemindai, buat_qr
from tugas import DataTugas

GELAP, BIRU, LATAR, PUTIH, TEKS = "#1e293b", "#2563eb", "#f1f5f9", "#ffffff", "#0f172a"
WARNA = {"Hadir": "#16a34a", "Izin": "#d97706", "Sakit": "#7c3aed", "Alfa": "#dc2626"}
FONT = ("Segoe UI", 10)
KOLOM_MHS = ("NIM", "Nama", "Kelas")
JEDA_SCAN = 3        # detik sebelum QR yang sama diproses lagi
BATAS_GAGAL = 100    # jumlah frame kosong berturut-turut sebelum kamera dimatikan
BATAS_HADIR = 75     # persen, di bawah ini diberi peringatan
BERKAS_TEMA = Path(__file__).with_name("tema.txt")
TEMA = {  # latar, panel, teks, baris selang-seling, kepala tabel
    "terang": ("#f1f5f9", "#ffffff", "#0f172a", "#f8fafc", "#e2e8f0"),
    "gelap": ("#0f172a", "#1e293b", "#f1f5f9", "#273449", "#334155"),
}
KARTU, BARIS, KEPALA = "#ffffff", "#f8fafc", "#e2e8f0"


def pilih_kelas(induk, db, aksi):
    kotak = tk.Frame(induk, bg=KARTU)
    kotak.pack(side="left", padx=4)
    tk.Label(kotak, text="Kelas", bg=KARTU, fg="#94a3b8", font=FONT).pack(anchor="w")
    c = ttk.Combobox(kotak, state="readonly", width=9, font=FONT)
    c.configure(postcommand=lambda: c.configure(values=["Semua", *db.daftar_kelas()]))
    c.set("Semua")
    c.pack(ipady=3)
    c.bind("<<ComboboxSelected>>", lambda e: aksi())
    return c


def kelas_dari(c):
    return "" if c.get() == "Semua" else c.get()


def tombol(induk, teks, aksi, warna=BIRU):
    # Label sebagai tombol, supaya warnanya juga tampil di macOS
    b = tk.Label(induk, text=teks, bg=warna, fg=PUTIH, font=(*FONT, "bold"),
                 padx=14, pady=7, cursor="hand2")
    b.pack(side="left", padx=4)
    b.bind("<Button-1>", lambda e: aksi())
    return b


def isian(induk, label, awal="", lebar=14):
    kotak = tk.Frame(induk, bg=KARTU)
    kotak.pack(side="left", padx=4)
    tk.Label(kotak, text=label, bg=KARTU, fg="#94a3b8", font=FONT).pack(anchor="w")
    var = tk.StringVar(value=awal)
    ttk.Entry(kotak, textvariable=var, width=lebar, font=FONT).pack(ipady=3)
    return var


def panel(induk):
    f = tk.Frame(induk, bg=KARTU, padx=10, pady=10)
    f.pack(fill="x", pady=(0, 10))
    return f


def urutkan(t, kolom, terbalik=False):
    def kunci(i):
        nilai = str(t.set(i, kolom))
        try:
            return (0, float(nilai.rstrip("%")), "")
        except ValueError:
            return (1, 0.0, nilai.casefold())

    for posisi, i in enumerate(sorted(t.get_children(), key=kunci, reverse=terbalik)):
        t.move(i, "", posisi)
        t.item(i, tags=("genap",) if posisi % 2 else ())
    t.heading(kolom, command=lambda: urutkan(t, kolom, not terbalik))


def buat_tabel(induk, kolom):
    bingkai = tk.Frame(induk, bg=KARTU)
    bingkai.pack(fill="both", expand=True)
    t = ttk.Treeview(bingkai, columns=kolom, show="headings")
    gulir = ttk.Scrollbar(bingkai, orient="vertical", command=t.yview)
    t.configure(yscrollcommand=gulir.set)
    gulir.pack(side="right", fill="y")
    for k in kolom:
        t.heading(k, text=k, command=lambda k=k: urutkan(t, k))
        t.column(k, width=80, anchor="w")
    t.tag_configure("genap", background=BARIS)
    t.pack(side="left", fill="both", expand=True)

    def pilih_semua(_):
        t.selection_set(t.get_children())
        return "break"

    t.bind("<Control-a>", pilih_semua)
    return t


def aman_csv(nilai):
    # Cegah Excel menjalankan isi sel sebagai rumus
    if isinstance(nilai, str) and len(nilai) > 1 and nilai.startswith(("=", "+", "-", "@")):
        return "'" + nilai
    return nilai


def isi_tabel(t, baris):
    t.delete(*t.get_children())
    for i, b in enumerate(baris):
        t.insert("", "end", values=b, tags=("genap",) if i % 2 else ())


class Aplikasi(tk.Tk):
    def __init__(self, dosen, halaman="Dashboard"):
        super().__init__()
        self.lanjut = None
        self.title("Sistem Absensi Mahasiswa")
        self.geometry("1100x680")
        self.minsize(950, 600)
        self.configure(bg=LATAR)
        self.db, self.pemindai, self.job = Database(), Pemindai(), None
        self.tg = DataTugas()
        self.aktif = "Dashboard"
        self.kode_terakhir, self.waktu_scan, self.gagal = None, 0.0, 0

        gaya = ttk.Style(self)
        gaya.theme_use("clam")
        gaya.configure("Treeview", rowheight=30, font=FONT, borderwidth=0)
        gaya.configure("Treeview.Heading", font=(*FONT, "bold"), background=KEPALA,
                       foreground=TEKS, padding=8, relief="flat")
        gaya.configure("Treeview", background=KARTU, fieldbackground=KARTU, foreground=TEKS)
        gaya.configure("TEntry", fieldbackground=KARTU, foreground=TEKS, insertcolor=TEKS)
        gaya.map("TCombobox", fieldbackground=[("readonly", KARTU)],
                 foreground=[("readonly", TEKS)])
        gaya.map("Treeview", background=[("selected", BIRU)], foreground=[("selected", PUTIH)])

        samping = tk.Frame(self, bg=GELAP, width=200)
        samping.pack(side="left", fill="y")
        samping.pack_propagate(False)
        tk.Label(samping, text="ABSENSI\nMahasiswa", bg=GELAP, fg=PUTIH,
                 font=("Segoe UI", 16, "bold"), pady=25).pack(fill="x")

        keluar = tk.Label(samping, text=f"Logout ({dosen})", bg=GELAP, fg="#fca5a5",
                          font=("Segoe UI", 11), anchor="w", padx=25, pady=11, cursor="hand2")
        keluar.pack(side="bottom", fill="x", pady=(0, 10))
        keluar.bind("<Button-1>", lambda e: self.keluar())

        for teks, aksi in (("Mode terang / gelap", self.ganti_tema),
                           ("Tambah akun dosen", self.tambah_dosen),
                           ("Backup database", self.backup)):
            m = tk.Label(samping, text=teks, bg=GELAP, fg="#cbd5e1", font=FONT,
                         anchor="w", padx=25, pady=7, cursor="hand2")
            m.pack(side="bottom", fill="x")
            m.bind("<Button-1>", lambda e, a=aksi: a())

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
                             ("Rekap", self.hal_rekap), ("Tugas", self.hal_tugas),
                             ("Scan QR", self.hal_scan)):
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
        self.buka(halaman)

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
                "Rekap": self.muat_rekap, "Tugas": self.muat_tugas}.get(nama)
        if muat:
            muat()

    def terpilih(self, t):
        nims = [str(t.set(i, "NIM")) for i in t.selection()]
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
        tengah = tk.Frame(f, bg=LATAR)
        tengah.pack(fill="x", pady=(0, 10))
        self.grafik = tk.Canvas(tengah, height=150, width=420, bg=KARTU, highlightthickness=0)
        self.grafik.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.grafik.bind("<Configure>", lambda e: self.gambar_grafik())
        kanan = tk.Frame(tengah, bg=KARTU, padx=10, pady=8)
        kanan.pack(side="left", fill="y")
        tk.Label(kanan, text=f"Kehadiran di bawah {BATAS_HADIR}%", bg=KARTU,
                 fg=WARNA["Alfa"], font=(*FONT, "bold")).pack(anchor="w")
        self.rendah = tk.Listbox(kanan, width=34, height=5, bg=KARTU, fg=TEKS, font=FONT,
                                 borderwidth=0, highlightthickness=0)
        self.rendah.pack()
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
        self.gambar_grafik()
        self.rendah.delete(0, "end")
        for r in self.db.rekap():
            persen = float(r[-1].rstrip("%"))
            if sum(r[3:-1]) and persen < BATAS_HADIR:
                self.rendah.insert("end", f"{r[-1]}  {r[1]} ({r[2]})")
        if not self.rendah.size():
            self.rendah.insert("end", "Tidak ada")

    def gambar_grafik(self):
        c = self.grafik
        c.delete("all")
        hari = [date.today() - timedelta(days=i) for i in range(6, -1, -1)]
        rows = self.db.riwayat(hari[0].isoformat(), hari[-1].isoformat())
        jumlah = [sum(r[0] == h.isoformat() and r[4] == "Hadir" for r in rows) for h in hari]
        lebar = max(c.winfo_width(), 420) / 7
        c.create_text(10, 12, text="Hadir 7 hari terakhir", anchor="w", fill=TEKS,
                      font=(*FONT, "bold"))
        for i, (h, n) in enumerate(zip(hari, jumlah)):
            x = lebar * i + lebar / 2
            atas = 125 - 75 * n / max(*jumlah, 1)
            c.create_rectangle(x - 16, atas, x + 16, 125, fill=WARNA["Hadir"], width=0)
            c.create_text(x, atas - 9, text=n, fill=TEKS, font=FONT)
            c.create_text(x, 138, text=h.strftime("%d/%m"), fill=TEKS, font=FONT)

    # ---------- Mahasiswa ----------
    def hal_mahasiswa(self, f):
        p = panel(f)
        self.nim = isian(p, "NIM")
        self.nama = isian(p, "Nama", lebar=25)
        self.kelas = isian(p, "Kelas", lebar=10)
        tombol(p, "+ Tambah", self.tambah)
        self.isian_mhs = [w for kotak in p.winfo_children() for w in kotak.winfo_children()
                          if isinstance(w, ttk.Entry)]
        for w in self.isian_mhs:
            w.bind("<Return>", lambda e: self.tambah())
        p = panel(f)
        self.cari = isian(p, "Cari NIM / Nama", lebar=30)
        self.cari.trace_add("write", lambda *a: self.muat_mahasiswa())
        self.k_mhs = pilih_kelas(p, self.db, self.muat_mahasiswa)
        tombol(p, "Edit", self.edit)
        tombol(p, "Impor CSV", self.impor, GELAP)
        tombol(p, "Buat QR", self.qr)
        tombol(p, "Hapus", self.hapus, WARNA["Alfa"])
        self.t_mhs = buat_tabel(f, KOLOM_MHS)

    def muat_mahasiswa(self):
        isi_tabel(self.t_mhs, self.db.mahasiswa(self.cari.get(), kelas_dari(self.k_mhs)))

    def tambah(self):
        data = [v.get().strip() for v in (self.nim, self.nama, self.kelas)]
        if not all(data):
            raise ValueError("NIM, Nama, dan Kelas wajib diisi")
        self.db.tambah(*data)
        for v in (self.nim, self.nama, self.kelas):
            v.set("")
        self.isian_mhs[0].focus_set()
        self.muat_mahasiswa()

    def hapus(self):
        nims = self.terpilih(self.t_mhs)
        if messagebox.askyesno("Hapus", f"Hapus {len(nims)} mahasiswa beserta riwayatnya?"):
            for nim in nims:
                self.db.hapus(nim)
                self.tg.hapus_mahasiswa(nim)
            self.muat_mahasiswa()

    def dialog(self, judul, kolom, aksi):
        d = tk.Toplevel(self, bg=KARTU, padx=20, pady=15)
        d.title(judul)
        d.transient(self)
        d.resizable(False, False)
        isi = []
        for label, awal, sandi in kolom:
            baris = tk.Frame(d, bg=KARTU)
            baris.pack(fill="x", pady=3)
            isi.append(isian(baris, label, awal, 30))
            if sandi:
                baris.winfo_children()[0].winfo_children()[1].config(show="•")

        def kirim():
            aksi(*(v.get() for v in isi))
            d.destroy()

        bawah = tk.Frame(d, bg=KARTU)
        bawah.pack(pady=(10, 0))
        tombol(bawah, "Simpan", kirim)
        d.bind("<Return>", lambda e: kirim())
        d.wait_visibility()
        d.grab_set()
        return d

    def edit(self):
        nims = self.terpilih(self.t_mhs)
        if len(nims) != 1:
            raise ValueError("Pilih satu mahasiswa saja")
        nim, nama, kelas = self.db.cari_nim(nims[0])

        def simpan(nama, kelas):
            self.db.ubah(nim, nama, kelas)
            self.muat_mahasiswa()

        self.dialog(f"Edit {nim}", [("Nama", nama, False), ("Kelas", kelas, False)], simpan)

    def impor(self):
        path = filedialog.askopenfilename(filetypes=[("CSV (NIM, Nama, Kelas)", "*.csv")])
        if path:
            masuk, lewat = self.db.impor(path)
            self.muat_mahasiswa()
            messagebox.showinfo("Impor", f"{masuk} mahasiswa ditambahkan, {lewat} baris "
                                         "dilewati (NIM ganda atau data tidak lengkap)")

    def tambah_dosen(self):
        def simpan(nama, sandi, ulang):
            if sandi != ulang:
                raise ValueError("Ulangan kata sandi tidak sama")
            buat_akun(nama, sandi)
            messagebox.showinfo("Akun", "Akun dosen ditambahkan")

        self.dialog("Tambah akun dosen", [("Username", "", False), ("Kata sandi", "", True),
                                          ("Ulangi kata sandi", "", True)], simpan)

    def backup(self):
        path = filedialog.asksaveasfilename(
            defaultextension=".db", initialfile=f"backup_absensi_{date.today()}.db",
            filetypes=[("Database", "*.db")])
        if path:
            self.db.backup(path)
            path_tugas = Path(path).with_name(f"{Path(path).stem}_tugas.db")
            self.tg.backup(path_tugas)
            messagebox.showinfo("Backup", "Backup berhasil disimpan (termasuk "
                                          f"{path_tugas.name})")

    def ganti_tema(self):
        baru = "terang" if LATAR == TEMA["gelap"][0] else "gelap"
        BERKAS_TEMA.write_text(baru, encoding="utf-8")
        self.lanjut = "tema"
        self.tutup()

    def qr(self):
        nims = self.terpilih(self.t_mhs)
        paths = [buat_qr(n) for n in nims]
        self.tampilkan_qr(nims, paths)

    def tampilkan_qr(self, nims, paths):
        jendela = tk.Toplevel(self, bg=KARTU, padx=20, pady=15)
        jendela.title("QR Mahasiswa")
        jendela.resizable(False, False)
        jendela.transient(self)  # selalu di atas jendela utama
        judul = tk.Label(jendela, bg=KARTU, fg=TEKS, font=("Segoe UI", 14, "bold"))
        judul.pack()
        layar = tk.Label(jendela, bg=KARTU)
        layar.pack(pady=10)
        tk.Label(jendela, text=f"Tersimpan di: {paths[0].parent}", bg=KARTU,
                 fg="#94a3b8", font=FONT, wraplength=400).pack()
        posisi = 0

        def tampil(geser=0):
            nonlocal posisi
            posisi = (posisi + geser) % len(paths)
            with Image.open(paths[posisi]) as berkas:
                gambar = ImageOps.contain(berkas.convert("RGB"), (400, 400),
                                          Image.Resampling.NEAREST)
            layar.foto = ImageTk.PhotoImage(gambar)  # simpan referensi agar tidak hilang
            layar.config(image=layar.foto)
            judul.config(text=f"NIM {nims[posisi]} ({posisi + 1}/{len(paths)})")

        if len(paths) > 1:
            navigasi = tk.Frame(jendela, bg=KARTU)
            navigasi.pack(pady=(10, 0))
            tombol(navigasi, "< Sebelumnya", lambda: tampil(-1), GELAP)
            tombol(navigasi, "Berikutnya >", lambda: tampil(1))
        tampil()

    # ---------- Absensi ----------
    def hal_absensi(self, f):
        p = panel(f)
        self.tgl = isian(p, "Tanggal (YYYY-MM-DD)", date.today().isoformat(), 20)
        self.k_absen = pilih_kelas(p, self.db, self.muat_absensi)
        tombol(p, "Tampilkan", self.muat_absensi, GELAP)
        for s in STATUS:
            tombol(p, s, lambda s=s: self.set_status(s), WARNA[s])
        tombol(p, "Sisanya Alfa", self.sisanya_alfa, "#475569")
        self.t_absen = buat_tabel(f, (*KOLOM_MHS, "Status"))

    def muat_absensi(self):
        tgl = cek_tanggal(self.tgl.get())
        status = self.db.status_tanggal(tgl)
        self.tgl_tampil = tgl
        isi_tabel(self.t_absen, [(*m, status.get(m[0], "-")) for m in self.db.mahasiswa(kelas=kelas_dari(self.k_absen))])

    def set_status(self, status):
        nims = self.terpilih(self.t_absen)
        if cek_tanggal(self.tgl.get()) != self.tgl_tampil:
            raise ValueError("Tanggal diubah. Klik Tampilkan dulu")
        for nim in nims:
            self.db.absen(nim, self.tgl_tampil, status)
        self.muat_absensi()
        self.t_absen.selection_set(
            [i for i in self.t_absen.get_children() if str(self.t_absen.set(i, "NIM")) in nims])

    def sisanya_alfa(self):
        if cek_tanggal(self.tgl.get()) != self.tgl_tampil:
            raise ValueError("Tanggal diubah. Klik Tampilkan dulu")
        sisa = [str(self.t_absen.set(i, "NIM")) for i in self.t_absen.get_children()
                if self.t_absen.set(i, "Status") == "-"]
        if not sisa:
            raise ValueError("Semua mahasiswa di tabel sudah diabsen")
        if messagebox.askyesno("Alfa", f"Tandai {len(sisa)} mahasiswa sebagai Alfa?"):
            for nim in sisa:
                self.db.absen(nim, self.tgl_tampil, "Alfa")
            self.muat_absensi()

    # ---------- Riwayat & Rekap ----------
    def laporan(self, f, nama, kolom, ambil):
        p = panel(f)
        awal = isian(p, "Dari tanggal")
        akhir = isian(p, "Sampai tanggal")

        kelas = pilih_kelas(p, self.db, lambda: muat())

        def data():
            a, b = awal.get().strip(), akhir.get().strip()
            a, b = (cek_tanggal(a) if a else a), (cek_tanggal(b) if b else b)
            if a and b and a > b:
                raise ValueError("Dari tanggal tidak boleh melewati Sampai tanggal")
            return ambil(a, b, kelas_dari(kelas))

        def muat():
            isi_tabel(tabel, data())

        def ekspor():
            baris = data()
            if not baris:
                raise ValueError("Tidak ada data untuk diekspor")
            path = filedialog.asksaveasfilename(
                defaultextension=".csv", initialfile=f"{nama}.csv", filetypes=[("CSV", "*.csv")])
            if path:
                try:
                    with open(path, "w", newline="", encoding="utf-8-sig") as berkas:
                        w = csv.writer(berkas, delimiter=";")
                        w.writerow(kolom)
                        w.writerows([aman_csv(v) for v in b] for b in baris)
                except PermissionError:
                    raise ValueError("Gagal menyimpan. Tutup file tersebut jika sedang dibuka "
                                     "di Excel, lalu coba lagi") from None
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

    # ---------- Tugas & Nilai ----------
    def hal_tugas(self, f):
        p = panel(f)
        self.judul_tugas = isian(p, "Judul tugas", lebar=28)
        self.kelas_tugas = pilih_kelas(p, self.db, lambda: None)
        self.tenggat = isian(p, "Tenggat (YYYY-MM-DD)",
                             (date.today() + timedelta(days=7)).isoformat(), 20)
        tombol(p, "+ Tambah Tugas", self.tambah_tugas)
        tombol(p, "Hapus Tugas", self.hapus_tugas, WARNA["Alfa"])
        atas = tk.Frame(f, bg=LATAR)
        atas.pack(fill="x", pady=(0, 10))
        self.t_tugas = buat_tabel(atas, ("ID", "Judul", "Kelas", "Tenggat"))
        self.t_tugas.configure(height=5, selectmode="browse")
        self.t_tugas.bind("<<TreeviewSelect>>", lambda e: self.muat_nilai())

        p = panel(f)
        self.isi_nilai = tk.StringVar()
        kotak = tk.Frame(p, bg=KARTU)
        kotak.pack(side="left", padx=4)
        tk.Label(kotak, text="Nilai (0-100)", bg=KARTU, fg="#94a3b8", font=FONT).pack(anchor="w")
        masukan = ttk.Entry(kotak, textvariable=self.isi_nilai, width=10, font=FONT)
        masukan.pack(ipady=3)
        masukan.bind("<Return>", lambda e: self.simpan_nilai())
        tombol(p, "Simpan Nilai", self.simpan_nilai, WARNA["Hadir"])
        tombol(p, "Hapus Nilai", self.hapus_nilai, WARNA["Alfa"])
        tombol(p, "Ekspor CSV", self.ekspor_nilai, GELAP)
        self.t_nilai = buat_tabel(f, (*KOLOM_MHS, "Nilai", "Rata-rata"))

    def muat_tugas(self):
        pilihan = self.t_tugas.selection()
        aktif = str(self.t_tugas.set(pilihan[0], "ID")) if pilihan else None
        isi_tabel(self.t_tugas, [(i, j, k or "Semua", t) for i, j, k, t in self.tg.daftar()])
        for baris in self.t_tugas.get_children():
            if str(self.t_tugas.set(baris, "ID")) == aktif:
                self.t_tugas.selection_set(baris)
        self.muat_nilai()

    def tugas_terpilih(self):
        pilihan = self.t_tugas.selection()
        if not pilihan:
            return None
        return self.tg.cari(int(self.t_tugas.set(pilihan[0], "ID")))

    def wajib_tugas(self):
        tugas = self.tugas_terpilih()
        if not tugas:
            raise ValueError("Pilih tugas di tabel atas dulu")
        return tugas

    def muat_nilai(self):
        tugas = self.tugas_terpilih()
        if not tugas:
            isi_tabel(self.t_nilai, [])
            return
        nilai, rata = self.tg.nilai_tugas(tugas[0]), self.tg.rata_rata()
        isi_tabel(self.t_nilai, [
            (*m, f"{nilai[m[0]]:g}" if m[0] in nilai else "-",
             f"{rata[m[0]]:.1f}" if m[0] in rata else "-")
            for m in self.db.mahasiswa(kelas=tugas[2])])

    def tambah_tugas(self):
        judul = self.judul_tugas.get().strip()
        if not judul:
            raise ValueError("Judul tugas wajib diisi")
        tenggat = cek_tanggal(self.tenggat.get().strip())
        self.tg.tambah(judul, kelas_dari(self.kelas_tugas), tenggat)
        self.judul_tugas.set("")
        self.muat_tugas()

    def hapus_tugas(self):
        tugas = self.wajib_tugas()
        if messagebox.askyesno("Hapus", f"Hapus tugas '{tugas[1]}' beserta nilainya?"):
            self.tg.hapus(tugas[0])
            self.muat_tugas()

    def pilih_lagi(self, nims):
        self.muat_nilai()
        self.t_nilai.selection_set(
            [i for i in self.t_nilai.get_children() if str(self.t_nilai.set(i, "NIM")) in nims])

    def simpan_nilai(self):
        tugas, nims = self.wajib_tugas(), self.terpilih(self.t_nilai)
        try:
            nilai = float(self.isi_nilai.get().strip().replace(",", "."))
        except ValueError:
            raise ValueError("Nilai harus berupa angka") from None
        if not 0 <= nilai <= 100:
            raise ValueError("Nilai harus antara 0 dan 100")
        for nim in nims:
            self.tg.beri_nilai(tugas[0], nim, nilai)
        self.isi_nilai.set("")
        self.pilih_lagi(nims)

    def hapus_nilai(self):
        tugas, nims = self.wajib_tugas(), self.terpilih(self.t_nilai)
        if messagebox.askyesno("Hapus", f"Hapus nilai {len(nims)} mahasiswa?"):
            for nim in nims:
                self.tg.hapus_nilai(tugas[0], nim)
            self.pilih_lagi(nims)

    def ekspor_nilai(self):
        tugas = self.wajib_tugas()
        baris = [self.t_nilai.item(i, "values") for i in self.t_nilai.get_children()]
        if not baris:
            raise ValueError("Tidak ada data untuk diekspor")
        path = filedialog.asksaveasfilename(
            defaultextension=".csv", initialfile=f"nilai_tugas_{tugas[0]}.csv",
            filetypes=[("CSV", "*.csv")])
        if path:
            try:
                with open(path, "w", newline="", encoding="utf-8-sig") as berkas:
                    w = csv.writer(berkas, delimiter=";")
                    w.writerow((*KOLOM_MHS, "Nilai", "Rata-rata"))
                    w.writerows([aman_csv(v) for v in b] for b in baris)
            except PermissionError:
                raise ValueError("Gagal menyimpan. Tutup file tersebut jika sedang dibuka "
                                 "di Excel, lalu coba lagi") from None
            messagebox.showinfo("Ekspor", "CSV berhasil disimpan")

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
        self.kode_terakhir, self.gagal = None, 0
        self.info.config(text="Arahkan QR ke kamera", fg=TEKS)
        self.putar()

    def putar(self):
        # Jadwalkan dulu, supaya stop_scan selalu bisa membatalkan dan melepas kamera
        self.job = self.after(30, self.putar)
        try:
            frame, kode = self.pemindai.baca()
            if frame is None:
                self.gagal += 1
                if self.gagal >= BATAS_GAGAL:
                    raise ValueError("Kamera tidak mengirim gambar. Periksa sambungan kamera")
            else:
                self.gagal = 0
                gambar = Image.fromarray(frame)
                gambar.thumbnail((640, 420))
                self.foto = ImageTk.PhotoImage(gambar)
                self.layar.config(image=self.foto)
            if kode:
                self.proses_kode(kode)
        except Exception:
            self.stop_scan()
            raise

    def proses_kode(self, kode):
        sekarang = time.monotonic()
        if kode == self.kode_terakhir and sekarang - self.waktu_scan < JEDA_SCAN:
            return
        self.kode_terakhir, self.waktu_scan = kode, sekarang
        m = self.db.cari_nim(kode)
        if not m:
            self.info.config(text="QR tidak terdaftar", fg=WARNA["Alfa"])
            return
        hari = date.today().isoformat()
        if self.db.status_tanggal(hari).get(m[0]) == "Hadir":
            self.info.config(text=f"Sudah tercatat hadir: {m[1]} ({m[0]})", fg=WARNA["Izin"])
            return
        self.db.absen(m[0], hari, "Hadir")
        self.info.config(text=f"HADIR: {m[1]} ({m[0]})", fg=WARNA["Hadir"])
        self.bell()

    def stop_scan(self):
        if self.job:
            self.after_cancel(self.job)
            self.job = None
            self.pemindai.berhenti()
            self.layar.config(image="")
            self.info.config(text="Kamera mati", fg=TEKS)

    def keluar(self):
        if messagebox.askyesno("Logout", "Keluar dari akun ini?"):
            self.lanjut = "logout"
            self.tutup()

    def tutup(self):
        self.stop_scan()
        self.tg.tutup()
        self.destroy()


if __name__ == "__main__":
    dosen, halaman = None, "Dashboard"
    while dosen := dosen or login():
        tema = "gelap" if BERKAS_TEMA.exists() and BERKAS_TEMA.read_text() == "gelap" else "terang"
        LATAR, KARTU, TEKS, BARIS, KEPALA = TEMA[tema]
        app = Aplikasi(dosen, halaman)
        app.mainloop()
        if app.lanjut == "logout":
            dosen, halaman = None, "Dashboard"
        elif app.lanjut == "tema":
            halaman = app.aktif
        else:
            break
