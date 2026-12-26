"""Pembuatan QR code dan pembacaan lewat webcam."""
import time
from pathlib import Path

import cv2
import qrcode

FOLDER_QR = Path(__file__).parent / "qr"


def buat_qr(nim):
    FOLDER_QR.mkdir(exist_ok=True)
    path = FOLDER_QR / f"{nim}.png"
    qrcode.make(nim).save(path)
    return path


class Pemindai:
    def __init__(self, jeda=3):
        self.kamera = None
        self.detektor = cv2.QRCodeDetector()
        self.jeda = jeda          # detik sebelum QR yang sama diproses lagi
        self.terakhir = {}

    def mulai(self):
        self.kamera = cv2.VideoCapture(0)
        if not self.kamera.isOpened():
            self.berhenti()
            raise RuntimeError("Kamera tidak bisa dibuka")

    def baca(self):
        """Kembalikan (frame_rgb, kode_baru)."""
        ok, frame = self.kamera.read()
        if not ok:
            return None, ""
        try:
            kode = self.detektor.detectAndDecode(frame)[0]
        except cv2.error:
            kode = ""
        if kode:
            sekarang = time.time()
            if sekarang - self.terakhir.get(kode, 0) < self.jeda:
                kode = ""
            else:
                self.terakhir[kode] = sekarang
        return cv2.cvtColor(frame, cv2.COLOR_BGR2RGB), kode

    def berhenti(self):
        if self.kamera is not None:
            self.kamera.release()
            self.kamera = None
