"""Versi SEDANG: GUI Tkinter satu jendela + SQLite."""
import csv
import sqlite3
import tkinter as tk
from datetime import date, datetime
from pathlib import Path
from tkinter import messagebox, ttk

FOLDER = Path(__file__).parent
db = sqlite3.connect(FOLDER / "absensi.db")
db.execute("PRAGMA foreign_keys = ON")
db.executescript("""
CREATE TABLE IF NOT EXISTS mahasiswa(nim TEXT PRIMARY KEY, nama TEXT, kelas TEXT);
CREATE TABLE IF NOT EXISTS absensi(
  nim TEXT REFERENCES mahasiswa(nim) ON DELETE CASCADE,
  tanggal TEXT, status TEXT, PRIMARY KEY(nim, tanggal));
""")

root = tk.Tk()
root.title("Absensi Mahasiswa")
root.geometry("900x500")
data_tabel = {"kolom": (), "baris": []}


def gagal(jenis, nilai, jejak):
    messagebox.showerror("Kesalahan", str(nilai))


root.report_callback_exception = gagal

var = {k: tk.StringVar() for k in ("NIM", "Nama", "Kelas", "Cari")}
var["Tanggal"] = tk.StringVar(value=date.today().isoformat())
var["Status"] = tk.StringVar(value="Hadir")

atas = ttk.Frame(root, padding=5)
atas.pack(fill="x")
for k in ("NIM", "Nama", "Kelas", "Cari"):
    ttk.Label(atas, text=k).pack(side="left", padx=3)
    ttk.Entry(atas, textvariable=var[k], width=15).pack(side="left")

tengah = ttk.Frame(root, padding=5)
tengah.pack(fill="x")
ttk.Label(tengah, text="Tanggal").pack(side="left")
ttk.Entry(tengah, textvariable=var["Tanggal"], width=12).pack(side="left", padx=3)
ttk.Combobox(tengah, textvariable=var["Status"], state="readonly", width=8,
             values=("Hadir", "Izin", "Sakit", "Alfa")).pack(side="left")

tabel = ttk.Treeview(root, show="headings")
tabel.pack(fill="both", expand=True, padx=5, pady=5)


def isi(kolom, baris):
    data_tabel.update(kolom=kolom, baris=baris)
    tabel.delete(*tabel.get_children())
    tabel["columns"] = kolom
    for k in kolom:
        tabel.heading(k, text=k)
        tabel.column(k, width=90)
    for b in baris:
        tabel.insert("", "end", values=b)


def tanggal():
    try:
        return datetime.strptime(var["Tanggal"].get().strip(), "%Y-%m-%d").date().isoformat()
    except ValueError:
        raise ValueError("Format tanggal harus YYYY-MM-DD") from None


def daftar():
    pola = f"%{var['Cari'].get().strip()}%"
    isi(("NIM", "Nama", "Kelas"), db.execute(
        "SELECT * FROM mahasiswa WHERE nim LIKE ? OR nama LIKE ? ORDER BY nim",
        (pola, pola)).fetchall())


def terpilih():
    if "NIM" not in data_tabel["kolom"] or not tabel.selection():
        raise ValueError("Pilih mahasiswa di tabel dulu")
    return [tabel.set(i, "NIM") for i in tabel.selection()]


def tambah():
    nim, nama, kelas = (var[k].get().strip() for k in ("NIM", "Nama", "Kelas"))
    if not (nim.isalnum() and nama and kelas):
        raise ValueError("Semua wajib diisi, NIM hanya huruf/angka")
    if db.execute("SELECT 1 FROM mahasiswa WHERE nim=?", (nim,)).fetchone():
        raise ValueError("NIM sudah terdaftar")
    with db:
        db.execute("INSERT INTO mahasiswa VALUES(?,?,?)", (nim, nama, kelas))
    for k in ("NIM", "Nama", "Kelas"):
        var[k].set("")
    daftar()


def hapus():
    nims = terpilih()
    if messagebox.askyesno("Hapus", "Hapus mahasiswa terpilih beserta riwayatnya?"):
        with db:
            db.executemany("DELETE FROM mahasiswa WHERE nim=?", [(n,) for n in nims])
        daftar()


def simpan_absen(nim, tgl, status):
    with db:
        db.execute("INSERT OR REPLACE INTO absensi VALUES(?,?,?)", (nim, tgl, status))


def absen():
    nims, tgl = terpilih(), tanggal()
    for nim in nims:
        simpan_absen(nim, tgl, var["Status"].get())
    messagebox.showinfo("Absensi", f"{len(nims)} mahasiswa: {var['Status'].get()} ({tgl})")


def riwayat(semua=False):
    syarat, nilai = ("", ()) if semua else ("WHERE a.tanggal=?", (tanggal(),))
    isi(("Tanggal", "NIM", "Nama", "Kelas", "Status"), db.execute(
        "SELECT a.tanggal,m.nim,m.nama,m.kelas,a.status FROM absensi a "
        f"JOIN mahasiswa m USING(nim) {syarat} ORDER BY a.tanggal DESC, m.nim", nilai).fetchall())


def rekap():
    rows = db.execute("""
        SELECT m.nim, m.nama, m.kelas,
          COALESCE(SUM(a.status='Hadir'),0), COALESCE(SUM(a.status='Izin'),0),
          COALESCE(SUM(a.status='Sakit'),0), COALESCE(SUM(a.status='Alfa'),0),
          COUNT(a.status)
        FROM mahasiswa m LEFT JOIN absensi a USING(nim)
        GROUP BY m.nim ORDER BY m.nim""").fetchall()
    isi(("NIM", "Nama", "Kelas", "Hadir", "Izin", "Sakit", "Alfa", "Persentase"),
        [(*r[:-1], f"{r[3] / r[-1] * 100 if r[-1] else 0:.1f}%") for r in rows])


def ekspor():
    rekap()
    with open(FOLDER / "rekap.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(data_tabel["kolom"])
        w.writerows(data_tabel["baris"])
    messagebox.showinfo("Ekspor", "Tersimpan: rekap.csv")


def buat_qr():
    import qrcode
    nims = terpilih()
    (FOLDER / "qr").mkdir(exist_ok=True)
    for nim in nims:
        qrcode.make(nim).save(FOLDER / "qr" / f"{nim}.png")
    messagebox.showinfo("QR", "QR tersimpan di folder qr")


def scan_qr():
    import cv2
    kamera = cv2.VideoCapture(0)
    if not kamera.isOpened():
        raise RuntimeError("Kamera tidak bisa dibuka")
    detektor, sudah, judul = cv2.QRCodeDetector(), {}, "Scan QR (Q = keluar)"
    pesan = "Arahkan QR ke kamera"
    try:
        while True:
            ok, frame = kamera.read()
            if not ok:
                break
            try:
                nim = detektor.detectAndDecode(frame)[0]
            except cv2.error:
                nim = ""
            if nim and nim not in sudah:
                sudah[nim] = True
                if db.execute("SELECT 1 FROM mahasiswa WHERE nim=?", (nim,)).fetchone():
                    simpan_absen(nim, date.today().isoformat(), "Hadir")
                    pesan = f"HADIR: {nim}"
                else:
                    pesan = "QR tidak terdaftar"
            cv2.putText(frame, pesan, (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2)
            cv2.imshow(judul, frame)
            if cv2.waitKey(1) & 0xFF == ord("q"):
                break
    finally:
        kamera.release()
        cv2.destroyAllWindows()
    var["Tanggal"].set(date.today().isoformat())
    riwayat()


bawah = ttk.Frame(root, padding=5)
bawah.pack(fill="x")
for i, (teks, aksi) in enumerate((("Tambah", tambah), ("Hapus", hapus), ("Daftar/Cari", daftar),
                   ("Simpan Absen", absen), ("Riwayat Tanggal", riwayat),
                   ("Semua Riwayat", lambda: riwayat(True)), ("Rekap", rekap),
                   ("Ekspor CSV", ekspor), ("Buat QR", buat_qr), ("Scan QR", scan_qr))):
    ttk.Button(bawah, text=teks, command=aksi, width=16).grid(row=i // 5, column=i % 5, padx=2, pady=2)

daftar()
root.mainloop()
