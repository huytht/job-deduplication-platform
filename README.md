# Job Deduplication Platform

**Đề tài: Hệ thống xử lý dữ liệu phân tán bằng Apache Spark và phát hiện, phân loại tin tuyển dụng trùng lặp bằng MinHashLSH và Random Forest trên tập dữ liệu Tinix**

Dự án được thực hiện cho học phần **Xử lý dữ liệu lớn, Cao học Công nghệ thông tin, HUFLIT**. Báo cáo phương pháp, thực nghiệm và giới hạn đánh giá: [MIT26210_TranHuynhTuongHuy.pdf](MIT26210_TranHuynhTuongHuy.pdf).

## Truy cập ứng dụng

**[Mở Cổng Việc Làm](https://career.huytht.cloud/)** · **[Đăng nhập nhanh theo vai trò](https://career.huytht.cloud/?login=1)**

Có thể tìm việc ngay trên trang chủ. Thử tìm `Java`, sau đó bật **Chỉ tin đại diện** để xem kết quả sau hợp nhất trong kho tham khảo.

Để thử quy trình công bố tin, chọn một trong bốn nút đăng nhập nhanh, không cần nhập tài khoản hay mật khẩu. Dùng cùng một trình duyệt và chọn **Đổi vai trò trải nghiệm** trong menu tài khoản để tiếp tục với cùng tin mẫu.

| Vai trò | Thao tác gợi ý |
|---|---|
| Người xem | Lưu một việc làm, soạn tin tuyển dụng mẫu và gửi kiểm tra. |
| Người rà soát | Mở hàng chờ, đối chiếu tin vừa gửi với các tin tương tự rồi duyệt. |
| Người xuất bản | Chọn tin đã duyệt, công bố rồi quay lại trang chủ để xem kết quả. |
| Quản trị viên | Xem hàng chờ và danh sách tài khoản mẫu của phiên. |

Phiên thử kéo dài tối đa 60 phút từ lần đăng nhập nhanh đầu tiên. Chỉ nhập dữ liệu mẫu. Tin công bố thử chỉ hiển thị trong phiên đó. Chế độ này khóa thao tác sửa tài khoản và xuất bản lại số liệu nghiên cứu.

## Kiến trúc triển khai

![Sơ đồ truy cập qua Nginx tới FastAPI, MongoDB, SQLite và Redis](kien-truc-trien-khai.png)

Spark và R xử lý dữ liệu theo lô bên ngoài VPS. Ứng dụng tra cứu trên chỉ mục SQLite và sử dụng các kết quả đã tính. MongoDB lưu tin, ánh xạ đại diện và dữ liệu nghiệp vụ. Phiên trải nghiệm chỉ đọc kho tham khảo và ghi dữ liệu thử vào cơ sở dữ liệu riêng.

## Chức năng

- Tìm việc trong một danh sách chung hoặc lọc theo nguồn. Tin đã công bố được xếp từ mới đến cũ, tiếp theo là tin tham khảo. BM25 xếp hạng chức danh trong kho tham khảo.
- Lọc tin đại diện trong kho tham khảo trước khi phân trang, gắn phiên ánh xạ vào cursor và khóa cache.
- Đăng ký, đăng nhập, lưu tin cá nhân; phân quyền người xem, người rà soát, người xuất bản và quản trị viên.
- Gửi tin mới, yêu cầu sửa, duyệt và công bố; xử lý ngoại lệ trùng lặp có nhật ký quyết định.
- Khám phá cụm và thống kê doanh nghiệp; trực quan hóa bằng R và bộ nhớ đệm Redis cho GET công khai.

## Kiến trúc xử lý

```text
Parquet → MongoDB jobs_raw → PySpark chuẩn hóa + Exact Hash
                              ↓
                         jobs_clean
                              ↓
             Blocking → MinHashLSH → Exact Jaccard → Luật thuộc tính
                              ↓
                 Tập cặp ứng viên được lưu dưới Parquet
                    ↙                         ↘
         MLlib đánh giá phân luồng      Union-Find trên driver
                                       + Spark SQL chọn đại diện
                                                ↓
                                    canonical_mapping theo phiên
                                                ↓
                      MongoDB / chỉ mục SQLite → FastAPI → Web

```

Nhánh MLlib là thí nghiệm đánh giá phân luồng độc lập, không quyết định tập cạnh hợp nhất đồ thị. Union-Find chạy trên driver; Spark SQL thực hiện chấm điểm, lập ánh xạ và tổng hợp. Các job RDD MapReduce chuẩn bị chỉ mục và thống kê BM25 theo lô; mỗi yêu cầu tìm kiếm không chạy lại Spark.

## Công nghệ

| Thành phần | Phiên bản/cấu hình |
|---|---|
| Python / Java | Python 3.11, JDK 17 trong image Spark |
| Apache Spark / Scala | PySpark 3.5.8 / Scala 2.12 |
| MongoDB / Spark Connector | 7.0.28 / 10.7.0 |
| R | 4.4.3; phụ thuộc ghi trong `renv.lock` |
| Web | FastAPI, Uvicorn, HTML/CSS/JavaScript |
| Tra cứu và cache | SQLite, BM25, Redis 7.2.3 |

## Cấu trúc mã nguồn

```text
src/
  ingest/          Nạp dữ liệu, chuẩn bị chỉ mục và đầu vào thống kê
  spark/           Chuẩn hóa, phát hiện trùng, hợp nhất và MapReduce
  r/               Các chương trình thống kê, đánh giá và vẽ biểu đồ
  web/             API, xác thực/phân quyền và giao diện người dùng
docker/            Dockerfile, Compose và script thiết lập quyền MongoDB
tests/             Unit, fixture, kiểm thử HTTP và trình duyệt
renv.lock          Khóa phụ thuộc R
MIT26210_TranHuynhTuongHuy.pdf        Báo cáo thực nghiệm
```

Số thứ tự 01–11 của script R dùng để tổ chức mã theo chức năng; không yêu cầu chạy tất cả nối tiếp. Mỗi chương trình cần đầu vào tương ứng. Một số tên collection, tệp kết quả và run ID giữ định danh lịch sử để đối chiếu thực nghiệm.

## Chuẩn bị và chạy

Repository chứa mã nguồn và báo cáo, không chứa dữ liệu gốc, kết quả dẫn xuất, chỉ mục SQLite, mô hình đã khớp hoặc tài khoản dịch vụ. Muốn chạy đủ chức năng, cần chuẩn bị các thành phần đó theo Phụ lục B của báo cáo.

1. Cài Docker với Compose. Đặt dữ liệu nguồn đúng phiên bản tại `data/data.parquet`; tạo các thư mục đầu ra theo chương trình cần chạy.
2. Cấu hình tài khoản MongoDB và quyền collection/view bằng các script trong `docker/`. Chuẩn bị riêng `.secrets/spark.env`, `.secrets/web.env`, `.secrets/proxy.env`; không đưa các tệp này vào Git. `prepare_product_secrets.py` chỉ tạo token proxy còn thiếu, không thay thế việc khởi tạo tài khoản MongoDB.
3. Thực hiện nạp và các job xử lý theo thứ tự phụ thuộc trong báo cáo, rồi dựng chỉ mục tìm kiếm và ánh xạ phục vụ. Script submit chính là `src/spark/submit_spark_job.sh`. Dữ liệu mới do người dùng gửi được lưu tách khỏi kho nghiên cứu.
4. Khi dữ liệu, tài khoản và chỉ mục đã sẵn sàng, khởi động dịch vụ:

```bash
docker compose -p job-deduplication-platform \
  -f docker/docker-compose.yml \
  -f docker/docker-compose.redis.yml \
  up -d --build mongo redis-cache web
```

Web cục bộ: `http://127.0.0.1:8088`. MongoDB được bind tại `127.0.0.1:27018`. Cấu hình Spark Standalone nằm trong `docker/docker-compose.standalone.yml`. Hai Worker trong thực nghiệm dùng chung một máy vật lý.

Tên project Compose `job-deduplication-platform` tách network và volume khỏi môi trường khác. Các cổng phải còn trống. Chỉ khởi động container chưa đủ để tái tạo toàn bộ dữ liệu phục vụ; không cần chạy lại benchmark khi các đầu ra hợp lệ đã có.

## Chạy Web trên máy ít RAM

Sau khi đã chuẩn bị MongoDB, chỉ mục SQLite và tài khoản dịch vụ, dùng thêm cấu hình sau trong cùng project Compose đang chứa dữ liệu. Giữ nguyên tùy chọn `-p` nếu đã dùng khi nạp dữ liệu.

```bash
docker compose -f docker/docker-compose.yml -f docker/docker-compose.redis.yml \
  -f docker/docker-compose.small.yml up -d mongo redis-cache web
```

Cấu hình này giới hạn MongoDB ở 768 MiB, Web ở 640 MiB và Redis ở 96 MiB. Tổng hạn mức CPU là 2 vCPU. Web dùng một tiến trình Uvicorn với tối đa 4 tác vụ đồng bộ qua AnyIO. Không chạy tác vụ Spark trong cấu hình phục vụ này. Hệ điều hành, Docker và proxy cần thêm RAM ngoài hạn mức container.

Web đọc các chỉ mục sẵn có trong `outputs/search_index`, `outputs/product_job_filters` và `outputs/canonical_serving`. Truy vấn chỉ có bộ lọc nâng cao lấy ID từ chỉ mục theo nhóm giá trị trước khi đọc nội dung từ MongoDB. Chế độ tìm trong nội dung có từ khóa vẫn sử dụng MongoDB. Web lưu các lựa chọn bộ lọc chung trong bộ nhớ theo phiên chỉ mục. Khi thay dữ liệu, xuất phiên bất biến mới và chuyển tệp `current.json` tương ứng. Khởi động lại Web để loại cả phản hồi Redis thuộc phiên trước.

## Kiểm thử và kết quả

`tests/` có kiểm thử unit, fixture Spark/R, quyền MongoDB, HTTP tìm kiếm/BM25, luồng nghiệp vụ và trình duyệt. Các phép thử live cần dữ liệu và dịch vụ đã khởi tạo. Bộ E2E có ghi dữ liệu thử rồi hoàn nguyên; không chạy tùy tiện trên môi trường đang có người sử dụng. Chromium có thể chỉ định bằng `TINIX_CHROMIUM_PATH`.

Báo cáo thực nghiệm dùng 606.878 bản ghi, giữ 478.693 đại diện theo quy tắc của hệ thống. Mức rút gọn này không đồng nghĩa mọi trường hợp hợp nhất đều đã được xác nhận đúng. Trên mẫu 200 cặp tự nhiên phân tầng, tỷ lệ duplicate xác nhận có trọng số ở nhóm high là 44,40% (CI 95%: 29,78–62,71%). Phạm vi đánh giá, cặp xung đột gián tiếp và giới hạn độ bao phủ được trình bày trong báo cáo.

## Nguồn dữ liệu

Dữ liệu nghiên cứu: [tinixai/vietnamese-job-descriptions trên Hugging Face](https://huggingface.co/datasets/tinixai/vietnamese-job-descriptions), revision `679c3a17347ff6ce769d9bf510c122a087493cf6`.

Đây là dự án học thuật độc lập. Tên nhà cung cấp dữ liệu được ghi để dẫn nguồn, không thể hiện quan hệ trực thuộc hoặc đại diện cho tổ chức đó. Việc sử dụng dữ liệu cần tuân theo điều kiện của nguồn cung cấp.

## Nginx và HTTPS trên VPS

Xem [hướng dẫn triển khai](deploy/README.md). Sau khi chuyển gói dữ liệu và trỏ DNS, chạy:

    sudo bash deploy/run-all.sh jobs.huytht.cloud EMAIL_CUA_BAN /root/job-platform-serving

Bộ cài thiết lập Nginx, Certbot, tự gia hạn, MongoDB, Redis và Web cho máy ít RAM.
