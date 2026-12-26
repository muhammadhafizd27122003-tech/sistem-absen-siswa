"""Penyimpanan tugas dan nilai (berkas terpisah: tugas.db)."""
import sqlite3
from pathlib import Path

BERKAS = Path(__file__).with_name("tugas.db")


class DataTugas:
    def __init__(self, path=BERKAS):
        self.kon = sqlite3.connect(path)
        self.kon.execute("PRAGMA foreign_keys = ON")
        self.kon.executescript("""
            CREATE TABLE IF NOT EXISTS tugas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                judul TEXT NOT NULL,
                kelas TEXT NOT NULL,      -- kosong berarti semua kelas
                tenggat TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS nilai (
                tugas_id INTEGER NOT NULL REFERENCES tugas(id) ON DELETE CASCADE,
                nim TEXT NOT NULL,
                nilai REAL NOT NULL,
                PRIMARY KEY (tugas_id, nim));
        """)

    def _jalankan(self, sql, *isi):
        with self.kon:  # otomatis commit
            self.kon.execute(sql, isi)

    def tambah(self, judul, kelas, tenggat):
        self._jalankan("INSERT INTO tugas (judul, kelas, tenggat) VALUES (?, ?, ?)",
                       judul, kelas, tenggat)

    def daftar(self):
        return self.kon.execute(
            "SELECT id, judul, kelas, tenggat FROM tugas ORDER BY tenggat, id").fetchall()

    def cari(self, tugas_id):
        return self.kon.execute(
            "SELECT id, judul, kelas, tenggat FROM tugas WHERE id = ?", (tugas_id,)).fetchone()

    def hapus(self, tugas_id):
        self._jalankan("DELETE FROM tugas WHERE id = ?", tugas_id)

    def beri_nilai(self, tugas_id, nim, nilai):
        self._jalankan("INSERT OR REPLACE INTO nilai VALUES (?, ?, ?)", tugas_id, nim, nilai)

    def hapus_nilai(self, tugas_id, nim):
        self._jalankan("DELETE FROM nilai WHERE tugas_id = ? AND nim = ?", tugas_id, nim)

    def hapus_mahasiswa(self, nim):
        self._jalankan("DELETE FROM nilai WHERE nim = ?", nim)

    def nilai_tugas(self, tugas_id):
        return dict(self.kon.execute(
            "SELECT nim, nilai FROM nilai WHERE tugas_id = ?", (tugas_id,)))

    def rata_rata(self):
        # Hanya dari tugas yang sudah dinilai
        return dict(self.kon.execute("SELECT nim, AVG(nilai) FROM nilai GROUP BY nim"))

    def backup(self, path):
        tujuan = sqlite3.connect(path)
        try:
            self.kon.backup(tujuan)
        finally:
            tujuan.close()

    def tutup(self):
        self.kon.close()
