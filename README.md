# ZaloFlaskPro - Flask + Socket.IO chat realtime

## Chức năng
- Giao diện chat kiểu Zalo: sidebar, danh sách chat, header, bong bóng tin nhắn.
- Đăng ký, đăng nhập, quản lý tài khoản đăng ký cho admin.
- Trạng thái online/offline realtime.
- Chat 1-1 và chat realtime nhiều phòng/nhóm.
- Tạo, sửa, xóa nhóm, đổi nền nhóm.
- Gửi ảnh/file.
- Đổi avatar.
- Dark mode.
- Voice/video call WebRTC 1-1 qua signaling Socket.IO.
- SQLite lưu user, nhóm, tin nhắn.

## Chạy local Windows
```powershell
cd ZaloFlaskPro
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python app.py
```
Mở: http://127.0.0.1:5000

Tài khoản mẫu:
- admin / 123456
- user1 / 123456
- user2 / 123456

## Chạy nhiều người trong cùng Wi-Fi
Trên máy chủ chạy `python app.py`, lấy IPv4 bằng:
```powershell
ipconfig
```
Máy khác mở: `http://IPV4-CUA-BAN:5000`

## Deploy bằng ngrok
```powershell
ngrok http 5000
```
Lấy link HTTPS ngrok gửi cho bạn bè.

## Deploy VPS Ubuntu
```bash
sudo apt update
sudo apt install python3-venv nginx -y
cd ZaloFlaskPro
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
gunicorn --worker-class gthread -w 1 --threads 100 -b 0.0.0.0:5000 app:app
```
Sau đó cấu hình Nginx reverse proxy tới `127.0.0.1:5000`.

## Lưu ý WebRTC
- Gọi voice/video cần HTTPS khi chạy qua internet. Ngrok có HTTPS sẵn.
- Mạng khó NAT có thể cần TURN server. Bản này dùng STUN miễn phí của Google để demo.
