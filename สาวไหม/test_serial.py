import serial
import time
import threading

def read_from_port(ser):
    """ฟังก์ชันสำหรับอ่านข้อมูลจาก Arduino อย่างต่อเนื่อง"""
    while True:
        try:
            if ser.in_waiting > 0:
                reading = ser.readline().decode('utf-8', errors='replace').strip()
                if reading:
                    print(f"\n[Arduino]: {reading}")
                    print(">> ", end="", flush=True)
        except Exception as e:
            print(f"\nเกิดข้อผิดพลาดในการอ่านข้อมูล: {e}")
            break
        time.sleep(0.1)

def main():
    # กำหนดพอร์ต USB ที่ต่อกับ Arduino
    # Windows มักจะเป็น 'COM3', 'COM4', ...
    # Linux/Raspberry Pi มักจะเป็น '/dev/ttyUSB0' หรือ '/dev/ttyACM0'
    port = 'COM3'  # เปลี่ยนให้ตรงกับพอร์ตของคุณ
    baudrate = 9600

    print(f"กำลังพยายามเชื่อมต่อกับ Arduino ที่พอร์ต {port}...")
    
    try:
        ser = serial.Serial(port, baudrate, timeout=1)
        time.sleep(2)  # รอให้ Arduino รีเซ็ตตัวหลังจากเชื่อมต่อ Serial
        print("เชื่อมต่อสำเร็จ!\n")
        
        print("=========================================")
        print(" คำสั่งที่สามารถพิมพ์เพื่อทดสอบ (พิมพ์ตัวพิมพ์เล็กหรือใหญ่ก็ได้):")
        print(" 1. STATUS   - ดูสถานะปัจจุบันของบอร์ด")
        print(" 2. START    - สั่งให้มอเตอร์ทำงาน")
        print(" 3. STOP     - สั่งหยุดมอเตอร์")
        print(" 4. TARGET X - ตั้งเป้าหมายจำนวนรอบ (เช่น TARGET 15)")
        print(" 5. EXIT     - ออกจากโปรแกรมทดสอบ")
        print("=========================================\n")

        # สร้าง Thread เพื่อรอรับข้อมูลจาก Arduino ตลอดเวลา
        thread = threading.Thread(target=read_from_port, args=(ser,), daemon=True)
        thread.start()

        while True:
            cmd = input(">> ")
            if cmd.strip().upper() == 'EXIT':
                print("กำลังปิดการเชื่อมต่อ...")
                break
            
            if cmd.strip():
                # ส่งคำสั่งไปที่ Arduino โดยลงท้ายด้วย \n
                ser.write((cmd + '\n').encode('utf-8'))
                
    except serial.SerialException as e:
        print(f"ไม่สามารถเชื่อมต่อได้: {e}")
        print("กรุณาตรวจสอบว่าระบุพอร์ตถูกต้อง และไม่ได้เปิด Serial Monitor ค้างไว้ในโปรแกรมอื่น")
    except KeyboardInterrupt:
        print("\nยกเลิกโดยผู้ใช้")
    finally:
        if 'ser' in locals() and ser.is_open:
            ser.close()
            print("ปิดการเชื่อมต่อแล้ว")

if __name__ == '__main__':
    main()
