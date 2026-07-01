import threading
import time
import tkinter as tk
from tkinter import simpledialog, messagebox
import cv2
import numpy as np
from PIL import Image, ImageTk
from collections import deque

class SilkDetectorApp:
    def __init__(self, window):
        self.window = window
        self.window.title("เครื่องตรวจวัดคุณภาพเส้นไหม 480x320")
        self.window.geometry("480x320")
        self.window.configure(bg="#1e1e1e")

        self.is_running = False
        self.current_denier = 0.0
        self.current_grade = "พร้อมทำงาน"
        self.current_roi_frame = None
        self.last_pixel_width = 0.0 
        self.PIXEL_TO_MM = 0.0075  
        self.camera_index = 0 

        self.setup_gui()

    def setup_gui(self):
        # --- ฝั่งซ้าย: พื้นที่แสดงผล (280x320) ---
        left_frame = tk.Frame(self.window, bg="#1e1e1e", width=280, height=320)
        left_frame.pack_propagate(False)
        left_frame.pack(side=tk.LEFT, padx=10, pady=5)

        tk.Label(left_frame, text="ขนาดเส้นไหม (DENIER)", fg="#aaaaaa", bg="#1e1e1e", font=("Arial", 10, "bold")).pack(anchor=tk.W)
        self.lbl_denier = tk.Label(left_frame, text="00.0", fg="#00ff00", bg="#1e1e1e", font=("Arial", 44, "bold"))
        self.lbl_denier.pack(pady=0)

        tk.Label(left_frame, text="กล้องส่องเส้นไหม (ระบบตรวจจับอัตโนมัติ)", fg="#aaaaaa", bg="#1e1e1e", font=("Arial", 9, "bold")).pack(anchor=tk.W)
        self.lbl_video = tk.Label(left_frame, bg="#000000", width=200, height=80)
        self.lbl_video.pack(pady=5)

        tk.Label(left_frame, text="เกรดเส้นไหม", fg="#aaaaaa", bg="#1e1e1e", font=("Arial", 10, "bold")).pack(anchor=tk.W)
        self.lbl_grade = tk.Label(left_frame, text="รอการตรวจสอบ", fg="#ffffff", bg="#333333", font=("Arial", 18, "bold"), width=16)
        self.lbl_grade.pack(pady=5)

        # --- ฝั่งขวา: แผงควบคุม (180x320) ---
        right_frame = tk.Frame(self.window, bg="#2d2d2d", width=180, height=320)
        right_frame.pack_propagate(False)
        right_frame.pack(side=tk.RIGHT, fill=tk.Y)

        tk.Label(right_frame, text="แผงควบคุมระบบ", fg="#ffffff", bg="#2d2d2d", font=("Arial", 11, "bold")).pack(pady=10)
        
        # ปุ่มเริ่ม/หยุดระบบ
        self.btn_toggle = tk.Button(right_frame, text="เริ่มทำงาน", bg="#00aa00", fg="white", font=("Arial", 14, "bold"), width=11, height=2, command=self.toggle_detection)
        self.btn_toggle.pack(pady=5)

        # ปุ่มสลับกล้อง
        self.btn_switch_cam = tk.Button(right_frame, text="กล้องหมายเลข: 0", bg="#444444", fg="white", font=("Arial", 9, "bold"), width=13, height=1, command=self.switch_camera)
        self.btn_switch_cam.pack(pady=5)

        # ปุ่มตั้งค่ามาตรฐาน
        self.btn_calib = tk.Button(right_frame, text="ตั้งค่ามาตรฐาน", bg="#555555", fg="white", font=("Arial", 11), width=11, height=1, command=self.calibrate_system)
        self.btn_calib.pack(pady=5)

        # แถบข้อความแสดงสถานะด้านล่างสุด
        self.lbl_status = tk.Label(right_frame, text="● ปิดระบบแล้ว", fg="#ffff00", bg="#2d2d2d", font=("Arial", 9))
        self.lbl_status.pack(side=tk.BOTTOM, pady=10)

    def toggle_detection(self):
        if not self.is_running:
            self.is_running = True
            self.btn_toggle.config(text="หยุดทำงาน", bg="#aa0000")
            self.lbl_status.config(text="● กำลังสแกน...", fg="#00ff00")
            self.camera_thread = threading.Thread(target=self.process_camera, daemon=True)
            self.camera_thread.start()
            self.update_gui_loop()
        else:
            self.is_running = False
            self.btn_toggle.config(text="เริ่มทำงาน", bg="#00aa00")
            self.lbl_status.config(text="● ปิดระบบแล้ว", fg="#ffff00")
            self.lbl_video.config(image="")
            self.current_roi_frame = None

    def switch_camera(self):
        self.camera_index = 1 if self.camera_index == 0 else 0
        self.btn_switch_cam.config(text=f"กล้องหมายเลข: {self.camera_index}")
        if self.is_running:
            self.lbl_status.config(text=f"● กำลังสลับไปกล้อง {self.camera_index}...", fg="#ffff00")

    def process_camera(self):
        active_camera_idx = self.camera_index
        cap = cv2.VideoCapture(active_camera_idx)
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        
        denier_history = deque(maxlen=10)

        while self.is_running:
            if active_camera_idx != self.camera_index:
                cap.release()
                active_camera_idx = self.camera_index
                cap = cv2.VideoCapture(active_camera_idx)
                cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
                cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
                self.lbl_status.config(text="● กำลังสแกน...", fg="#00ff00")

            ret, frame = cap.read()
            if not ret: 
                time.sleep(0.2)
                continue

            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            roi = gray[200:280, 220:420]
            blurred = cv2.GaussianBlur(roi, (5, 5), 0)
            
            # ใช้ Adaptive Thresholding เพื่อแก้ปัญหาแสงไม่สม่ำเสมอ
            # และใช้ THRESH_BINARY_INV เพื่อให้เส้นไหมเป็นสีขาว พื้นหลังสีดำ
            thresh = cv2.adaptiveThreshold(
                blurred, 255,
                cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                cv2.THRESH_BINARY_INV, 11, 2
            )
            
            # ลดสัญญาณรบกวน (Noise)
            kernel = np.ones((3, 3), np.uint8)
            morph = cv2.morphologyEx(thresh, cv2.MORPH_OPEN, kernel, iterations=1)
            morph = cv2.morphologyEx(morph, cv2.MORPH_CLOSE, kernel, iterations=1)

            self.current_roi_frame = morph.copy()

            # หา Contours ของเส้นไหม
            contours, _ = cv2.findContours(morph, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            
            w_px = 0.0
            if contours:
                c = max(contours, key=cv2.contourArea)
                if cv2.contourArea(c) > 20: # ตัดจุดรบกวนเล็กๆ ออก
                    rect = cv2.minAreaRect(c)
                    w_px = min(rect[1]) # ด้านที่สั้นกว่าของกล่องคือความกว้างของเส้นไหม

            if w_px > 0:
                self.last_pixel_width = w_px  
                
                mm_width = w_px * self.PIXEL_TO_MM
                calculated_denier = mm_width * 150.0
                
                denier_history.append(calculated_denier)
                avg_denier = sum(denier_history) / len(denier_history)
                self.current_denier = round(avg_denier, 1)

                if 13.0 <= self.current_denier <= 15.0: self.current_grade = "เกรด A"
                elif 10.0 <= self.current_denier <= 18.0: self.current_grade = "เกรด B"
                else: self.current_grade = "เกรด C"
            else:
                self.last_pixel_width = 0.0
                self.current_denier = 0.0
                self.current_grade = "ไม่พบเส้นไหม"
                denier_history.clear()

            time.sleep(0.05)
            
        cap.release()

    def update_gui_loop(self):
        if self.is_running:
            self.lbl_denier.config(text=f"{self.current_denier}")
            if self.current_grade == "เกรด A": self.lbl_grade.config(text="เกรด A", bg="#00aa00", fg="white")
            elif self.current_grade == "เกรด B": self.lbl_grade.config(text="เกรด B", bg="#cc9900", fg="white")
            elif self.current_grade == "เกรด C": self.lbl_grade.config(text="เกรด C", bg="#aa0000", fg="white")
            else: self.lbl_grade.config(text=self.current_grade, bg="#333333", fg="white")
            
            if self.current_roi_frame is not None:
                rgb_roi = cv2.cvtColor(self.current_roi_frame, cv2.COLOR_GRAY2RGB)
                img_pil = Image.fromarray(rgb_roi)
                self.img_tk = ImageTk.PhotoImage(image=img_pil)
                self.lbl_video.config(image=self.img_tk)

            self.window.after(200, self.update_gui_loop)

    def calibrate_system(self):
        if not self.is_running:
            messagebox.showwarning("ข้อผิดพลาด", "กรุณากดปุ่ม เริ่มทำงาน เพื่อเปิดกล้องก่อนทำการตั้งค่ามาตรฐาน")
            return
        
        if self.last_pixel_width == 0.0:
            messagebox.showwarning("ข้อผิดพลาด", "กล้องยังจับไม่เจอเส้นไหม กรุณาจัดตำแหน่งเส้นไหมให้ผ่านหน้ากล้องก่อน")
            return

        target_denier = simpledialog.askfloat(
            "ระบบตั้งค่ามาตรฐาน (Calibration)", 
            "กรุณาใส่ขนาด Denier จริงของไหมตัวอย่างที่อยู่หน้ากล้องตอนนี้:",
            minvalue=1.0, maxvalue=100.0
        )
        
        if target_denier is not None:
            try:
                new_pixel_to_mm = target_denier / (self.last_pixel_width * 150.0)
                self.PIXEL_TO_MM = new_pixel_to_mm
                messagebox.showinfo(
                    "สำเร็จ", 
                    f"ตั้งค่ามาตรฐานสำเร็จ!\nค่าสัดส่วนใหม่คือ: {self.PIXEL_TO_MM:.6f} มม./พิกเซล"
                )
            except ZeroDivisionError:
                messagebox.showerror("ข้อผิดพลาด", "ไม่สามารถคำนวณได้")

if __name__ == "__main__":
    root = tk.Tk()
    app = SilkDetectorApp(root)
    root.mainloop()