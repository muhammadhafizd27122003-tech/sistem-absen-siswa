"""Lapisan database (SQLite). Tidak berisi kode tampilan."""
import csv
import sqlite3
from datetime import datetime
from pathlib import Path

STATUS = ("Hadir", "Izin", "Sakit", "Alfa")


def cek_tanggal(teks):
    """Kembalikan tanggal YYYY-MM-DD yang valid, atau ValueError."""
    try:
        return datetime.strptime(teks.strip(), "%Y-%m-%d").date().isoformat()
    except ValueError:
        raise ValueError("Format tanggal harus YYYY-MM-DD") from None


class Database:
    def __init__(self, path=Path(__file__).parent / "absensi.db"):
        self.conn = sqlite3.connect(path)
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS mahasiswa(
                nim TEXT PRIMARY KEY, nama TEXT NOT NULL, kelas TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS absensi(
                nim TEXT NOT NULL REFERENCES mahasiswa(nim) ON DELETE CASCADE,
                tanggal TEXT NOT NULL,
                status TEXT NOT NULL CHECK(status IN ('Hadir','Izin','Sakit','Alfa')),
                PRIMARY KEY(nim, tanggal));
        """)

    def tambah(self, nim, nama, kelas):
        nim, nama, kelas = nim.strip(), nama.strip(), kelas.strip()
        if not (nim.isalnum() and nama and kelas):
            raise ValueError("Semua wajib diisi, NIM hanya huruf/angka")
        try:
            with self.conn:
                self.conn.execute("INSERT INTO mahasiswa VALUES(?,?,?)", (nim, nama, kelas))
        except sqlite3.IntegrityError:
            raise ValueError("NIM sudah terdaftar") from None

    def hapus(self, nim):
        with self.conn:
            self.conn.execute("DELETE FROM mahasiswa WHERE nim=?", (nim,))

    def mahasiswa(self, kata="", kelas=""):
        pola = f"%{kata.strip()}%"
        return self.conn.execute(
            "SELECT nim,nama,kelas FROM mahasiswa WHERE (nim LIKE ? OR nama LIKE ?) "
            "AND (?='' OR kelas=?) ORDER BY nim", (pola, pola, kelas, kelas)).fetchall()

    def daftar_kelas(self):
        return [r[0] for r in self.conn.execute(
            "SELECT DISTINCT kelas FROM mahasiswa ORDER BY kelas")]

    def ubah(self, nim, nama, kelas):
        nama, kelas = nama.strip(), kelas.strip()
        if not (nama and kelas):
            raise ValueError("Nama dan Kelas wajib diisi")
        with self.conn:
            self.conn.execute("UPDATE mahasiswa SET nama=?, kelas=? WHERE nim=?", (nama, kelas, nim))

    def impor(self, path):
        """Impor CSV berkolom NIM, Nama, Kelas. Hasil: (masuk, dilewati)."""
        try:
            teks = Path(path).read_text(encoding="utf-8-sig")
        except UnicodeDecodeError:
            teks = Path(path).read_text(encoding="cp1252")
        baris = teks.splitlines()
        pemisah = ";" if baris and ";" in baris[0] else ","
        masuk = lewat = 0
        for r in csv.reader(baris, delimiter=pemisah):
            if not any(r) or r[0].strip().lower() == "nim":
                continue
            try:
                self.tambah(*r[:3])
                masuk += 1
            except (ValueError, TypeError):
                lewat += 1
        return masuk, lewat

    def backup(self, path):
        asal = self.conn.execute("PRAGMA database_list").fetchone()[2]
        if asal and Path(path).resolve() == Path(asal).resolve():
            raise ValueError("Pilih nama lain, jangan menimpa database yang sedang dipakai")
        tujuan = sqlite3.connect(path)
        try:
            self.conn.backup(tujuan)
        finally:
            tujuan.close()

    def cari_nim(self, nim):
        return self.conn.execute("SELECT nim,nama,kelas FROM mahasiswa WHERE nim=?", (nim,)).fetchone()

    def absen(self, nim, tanggal, status):
        with self.conn:
            self.conn.execute(
                "INSERT INTO absensi VALUES(?,?,?) "
                "ON CONFLICT(nim,tanggal) DO UPDATE SET status=excluded.status",
                (nim, cek_tanggal(tanggal), status))

    def status_tanggal(self, tanggal):
        return dict(self.conn.execute(
            "SELECT nim,status FROM absensi WHERE tanggal=?", (cek_tanggal(tanggal),)))

    @staticmethod
    def _filter(awal, akhir):
        syarat, nilai = "", []
        if awal.strip():
            syarat += " AND a.tanggal >= ?"
            nilai.append(cek_tanggal(awal))
        if akhir.strip():
            syarat += " AND a.tanggal <= ?"
            nilai.append(cek_tanggal(akhir))
        return syarat, nilai

    def riwayat(self, awal="", akhir="", kelas=""):
        syarat, nilai = self._filter(awal, akhir)
        return self.conn.execute(
            "SELECT a.tanggal,m.nim,m.nama,m.kelas,a.status FROM absensi a "
            f"JOIN mahasiswa m USING(nim) WHERE (?='' OR m.kelas=?){syarat} "
            "ORDER BY a.tanggal DESC, m.nim", [kelas, kelas, *nilai]).fetchall()

    def rekap(self, awal="", akhir="", kelas=""):
        syarat, nilai = self._filter(awal, akhir)
        hitung = ",".join(f"COALESCE(SUM(a.status='{s}'),0)" for s in STATUS)
        rows = self.conn.execute(
            f"SELECT m.nim,m.nama,m.kelas,{hitung},COUNT(a.status) FROM mahasiswa m "
            f"LEFT JOIN absensi a ON a.nim=m.nim{syarat} WHERE (?='' OR m.kelas=?) "
            "GROUP BY m.nim ORDER BY m.nim", [*nilai, kelas, kelas]).fetchall()
        return [(*r[:-1], f"{r[3] / r[-1] * 100 if r[-1] else 0:.1f}%") for r in rows]
