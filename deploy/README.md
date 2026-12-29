# Triển khai Web trên VPS

Hỗ trợ Ubuntu 24.04 hoặc Debian 12/13 với systemd, 2 vCPU, 2 GB RAM và khoảng 30 GB đĩa trống. Nginx và Certbot chạy trên máy chủ. MongoDB, Redis và Web/R chạy bằng Docker. Spark xử lý ở máy nghiên cứu, VPS phục vụ kết quả.

## Xuất gói dữ liệu từ máy hiện tại

Từ repo GitHub, chạy khi MongoDB nguồn hoạt động. Tạm ngừng thao tác ghi trong lúc xuất để giữ dữ liệu nhất quán.

    python3 deploy/export-serving.py --source ../Cuoi_Ky_Tinix --out /tmp/job-platform-serving
    scp -r /tmp/job-platform-serving root@IP_VPS:/root/

Gói chứa dữ liệu ứng dụng, tài khoản có mật khẩu băm, chỉ mục và các bảng/ảnh phục vụ. Giữ gói riêng và chuyển qua SSH, không đưa lên Git. Script không xuất tài khoản quản trị MongoDB. VPS tạo tài khoản dịch vụ mới. Nếu xuất thất bại, xuất lại vào thư mục mới. Gói hoàn tất phải có EXPORT_COMPLETE.

## Một lệnh trên VPS

Clone repo trước và chuyển gói dữ liệu lên VPS. Trỏ bản ghi DNS A của tên miền về IPv4 VPS. Nếu có AAAA, trỏ đúng IPv6. Mở TCP 80/443 tại nhà cung cấp và hệ điều hành, giữ cổng SSH hiện có.

    sudo bash deploy/run-all.sh jobs.huytht.cloud EMAIL_CUA_BAN /root/job-platform-serving

Thay EMAIL_CUA_BAN bằng email của bạn. Script cài Docker Compose, Nginx, Certbot, xác minh SHA-256, nhập dữ liệu một lần, tạo quyền MongoDB, dựng Web và cấp HTTPS. Dựng image lần đầu cần Internet và có thể mất nhiều phút. Script không thay đổi firewall hoặc tắt dịch vụ đang có.

Chạy lại cùng lệnh để tiếp tục sau lỗi hoặc khởi động lại. Dữ liệu đã nhập không bị nhập lại. Thay gói dữ liệu cần quy trình sao lưu và nhập riêng. Không chạy docker compose down -v vì lệnh này xóa volume MongoDB.

Mật khẩu ban đầu của các tài khoản được tạo mới nằm trong deploy/state/ui_accounts.json, chỉ root đọc được. Tài khoản cùng tên đã có trong gói xuất được giữ nguyên mật khẩu. Đổi mật khẩu demo trước khi chia sẻ link. Không cho đăng nhập nhanh vào tài khoản nhân sự thật. Thư mục deploy/state đã bị loại khỏi Git.

## Kiểm tra và vận hành

    sudo docker compose -f deploy/compose.yml ps
    sudo docker compose -f deploy/compose.yml logs --tail 60 web
    sudo nginx -t
    sudo systemctl list-timers job-platform-renew.timer
    sudo certbot renew --dry-run
    sudo journalctl -u job-platform-renew.service --since today

Timer kiểm tra gia hạn hai lần/ngày, với độ trễ ngẫu nhiên tối đa một giờ. Chỉ khi gia hạn thành công, deploy hook kiểm tra Nginx rồi reload. Giữ cổng 80 mở để xác thực HTTP-01. Certbot có thể đã có timer của hệ điều hành, cơ chế khóa của Certbot tránh chạy đồng thời. Không tự sửa tệp renewal.

Nếu cấp chứng chỉ thất bại do DNS hoặc firewall, sửa rồi chạy lại lệnh cài. Chỉ chia sẻ link khi script báo Ready và HTTPS hoạt động. Sau reboot, Docker và Nginx tự khởi động, timer gia hạn vẫn hoạt động. Sao lưu volume MongoDB và deploy/state trước khi cập nhật máy chủ.

Tham khảo cơ chế webroot, deploy hook và gia hạn tại https://eff-certbot.readthedocs.io/en/stable/using.html#renewing-certificates . Cấp chứng chỉ thật và kiểm thử Internet cần VPS cùng DNS trỏ đúng.

## Phiên trải nghiệm tách biệt (tùy chọn)

Chỉ bật sau khi cấu hình HTTPS, xác thực proxy và MongoDB đã hoạt động. Từ thư mục gốc của dự án trên VPS, chạy một lần với một tiến trình FastAPI.

```bash
python3 deploy/enable-demo.py &&
docker compose -f deploy/compose.yml up -d --no-deps --no-build --force-recreate web
```

Mở đường dẫn `/?login=1` trên tên miền đã cấu hình. Dịch vụ dùng tài khoản MongoDB riêng, chỉ đọc bảy collection tham khảo và ghi vào `career_demo`. Giữ kín `deploy/state/web.env`. Tối đa 16 phiên đồng thời, mỗi phiên tối đa 60 phút. Đăng xuất giữ vùng thử để chuyển vai trò trong cùng trình duyệt. Dữ liệu thử được dọn sau khi hết hạn hoặc khi tiến trình web khởi động lại. Chế độ này không hỗ trợ nhiều worker vì danh sách phiên được quản lý trong bộ nhớ của tiến trình.
