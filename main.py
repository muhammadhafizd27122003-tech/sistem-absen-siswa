"""Versi MUDAH: menu di terminal, data disimpan di data.json."""
import csv
import json
from datetime import date, datetime
from pathlib import Path

FOLDER = Path(__file__).parent
FILE_DATA = FOLDER / "data.json"
STATUS = {"1": "Hadir", "2": "Izin", "3": "Sakit", "4": "Alfa"}


def muat():
    if FILE_DATA.exists():
        return json.loads(FILE_DATA.read_text(encoding="utf-8"))
    return {"mahasiswa": {}, "absensi": {}}


def simpan():
    FILE_DATA.write_text(json.dumps(data, indent=2), encoding="utf-8")


data = muat()


def input_tanggal(pesan, boleh_kosong=False):
    while True:
        teks = input(pesan).strip()
        if not teks:
            return "" if boleh_kosong else date.today().isoformat()
        try:
            return datetime.strptime(teks, "%Y-%m-%d").date().isoformat()
        except ValueError:
            print("Format salah. Contoh: 2026-12-23")


def tampilkan(daftar):
    if not daftar:
        print("Tidak ada data.")
        return
    print(f"{'NIM':<15}{'Nama':<25}{'Kelas':<10}")
    for nim, m in sorted(daftar.items()):
        print(f"{nim:<15}{m['nama']:<25}{m['kelas']:<10}")


def tambah():
    nim = input("NIM: ").strip()
    nama = input("Nama: ").strip()
    kelas = input("Kelas: ").strip()
    if not (nim.isalnum() and nama and kelas):
        print("Semua wajib diisi, NIM hanya huruf/angka.")
    elif nim in data["mahasiswa"]:
        print("NIM sudah terdaftar.")
    else:
        data["mahasiswa"][nim] = {"nama": nama, "kelas": kelas}
        simpan()
        print("Berhasil ditambahkan.")


def hapus():
    nim = input("NIM yang dihapus: ").strip()
    if nim not in data["mahasiswa"]:
        print("NIM tidak ditemukan.")
        return
    if input("Yakin? Riwayat absennya ikut terhapus (y/n): ").lower() != "y":
        return
    del data["mahasiswa"][nim]
    for harian in data["absensi"].values():
        harian.pop(nim, None)
    simpan()
    print("Data dihapus.")


def absensi():
    if not data["mahasiswa"]:
        print("Belum ada mahasiswa.")
        return
    tgl = input_tanggal("Tanggal YYYY-MM-DD (Enter = hari ini): ")
    harian = data["absensi"].setdefault(tgl, {})
    for nim, m in sorted(data["mahasiswa"].items()):
        while True:
            p = input(f"{nim} {m['nama']} [1=Hadir 2=Izin 3=Sakit 4=Alfa, Enter=lewati]: ").strip()
            if p == "" or p in STATUS:
                break
            print("Pilihan tidak valid.")
        if p:
            harian[nim] = STATUS[p]
            simpan()


def riwayat():
    awal = input_tanggal("Dari tanggal (Enter = semua): ", True)
    akhir = input_tanggal("Sampai tanggal (Enter = semua): ", True)
    ada = False
    for tgl, harian in sorted(data["absensi"].items()):
        if (awal and tgl < awal) or (akhir and tgl > akhir):
            continue
        for nim, status in sorted(harian.items()):
            print(f"{tgl}  {nim:<15}{data['mahasiswa'][nim]['nama']:<25}{status}")
            ada = True
    if not ada:
        print("Tidak ada riwayat.")


def rekap():
    kolom = ["NIM", "Nama", "Kelas", "Hadir", "Izin", "Sakit", "Alfa", "Persentase"]
    baris = []
    for nim, m in sorted(data["mahasiswa"].items()):
        catatan = [h[nim] for h in data["absensi"].values() if nim in h]
        jumlah = [catatan.count(s) for s in STATUS.values()]
        persen = jumlah[0] / len(catatan) * 100 if catatan else 0
        baris.append([nim, m["nama"], m["kelas"], *jumlah, f"{persen:.1f}%"])
    print(" | ".join(kolom))
    for b in baris:
        print(" | ".join(map(str, b)))
    if input("Ekspor ke CSV? (y/n): ").lower() == "y":
        try:
            with open(FOLDER / "rekap.csv", "w", newline="", encoding="utf-8-sig") as f:
                w = csv.writer(f, delimiter=";")
                w.writerow(kolom)
                w.writerows(baris)
            print("Tersimpan: rekap.csv")
        except PermissionError:
            print("Gagal. Tutup dulu rekap.csv di Excel.")


def cari():
    kata = input("NIM atau nama: ").strip().lower()
    tampilkan({n: m for n, m in data["mahasiswa"].items()
               if kata in n.lower() or kata in m["nama"].lower()})


def buat_qr():
    nim = input("NIM: ").strip()
    if nim not in data["mahasiswa"]:
        print("NIM tidak ditemukan.")
        return
    try:
        import qrcode
    except ImportError:
        print("Jalankan dulu: pip install qrcode[pil]")
        return
    (FOLDER / "qr").mkdir(exist_ok=True)
    qrcode.make(nim).save(FOLDER / "qr" / f"{nim}.png")
    print(f"Tersimpan: qr/{nim}.png")


def scan_qr():
    try:
        import cv2
    except ImportError:
        print("Jalankan dulu: pip install opencv-python")
        return
    kamera = cv2.VideoCapture(0)
    if not kamera.isOpened():
        print("Kamera tidak bisa dibuka.")
        return
    detektor = cv2.QRCodeDetector()
    sudah = set()
    print("Arahkan QR ke kamera. Tekan Q di jendela kamera untuk selesai.")
    while True:
        ok, frame = kamera.read()
        if not ok:
            break
        try:
            nim = detektor.detectAndDecode(frame)[0]
        except cv2.error:
            nim = ""
        if nim and nim not in sudah:
            sudah.add(nim)
            if nim in data["mahasiswa"]:
                data["absensi"].setdefault(date.today().isoformat(), {})[nim] = "Hadir"
                simpan()
                print(f"HADIR: {nim} {data['mahasiswa'][nim]['nama']}")
            else:
                print(f"QR tidak terdaftar: {nim}")
        cv2.imshow("Scan QR (Q = keluar)", frame)
        if cv2.waitKey(1) & 0xFF == ord("q"):
            break
    kamera.release()
    cv2.destroyAllWindows()


MENU = [("Tambah mahasiswa", tambah), ("Hapus mahasiswa", hapus),
        ("Daftar mahasiswa", lambda: tampilkan(data["mahasiswa"])),
        ("Absensi", absensi), ("Riwayat", riwayat), ("Rekap & ekspor CSV", rekap),
        ("Cari mahasiswa", cari), ("Buat QR", buat_qr), ("Scan QR", scan_qr)]

if __name__ == "__main__":
    while True:
        print("\n=== SISTEM ABSENSI MAHASISWA ===")
        for i, (label, _) in enumerate(MENU, 1):
            print(f"{i}. {label}")
        print("0. Keluar")
        pilih = input("Pilih: ").strip()
        if pilih == "0":
            break
        if pilih.isdigit() and 1 <= int(pilih) <= len(MENU):
            MENU[int(pilih) - 1][1]()
        else:
            print("Menu tidak ada.")
