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

Mở Bash tại thư mục gốc của kho mã. Lệnh kiểm tra BM25 độc lập với Docker và dữ liệu nguồn.

```bash
python3 -B -m unittest discover -s tests -p 'test_bm25.py'
```

### 1. Chuẩn bị môi trường cục bộ

Dùng Bash trên Linux, Python 3.11, Docker Engine có Docker Compose v2 hỗ trợ `--wait`, `curl` và `sha256sum`. Cần Internet để tải ảnh Docker, thư viện và dữ liệu. Kiểm tra Docker đang trỏ tới **máy cục bộ**. Các cổng 27018 và 8088 phải trống. Spark Standalone dùng thêm 18080 và các cổng Worker trong `docker/docker-compose.standalone.yml`.

**Muốn kiểm tra giao diện và đăng nhập**, chỉ cần làm mục 1–3. Kho tin ban đầu trống. **Muốn tra cứu dữ liệu nghiên cứu**, làm tiếp mục 4–7. Khi chạy các bước nhiều lệnh, dừng ngay nếu bất kỳ lệnh nào thất bại. Các tác vụ Spark toàn tập cần máy có SSD, đủ dung lượng cho Parquet, MongoDB và tệp tạm, đồng thời đủ RAM cho driver 6 GiB cùng các dịch vụ. Không chạy lại các tác vụ này mỗi lần mở web.

Từ thư mục mã nguồn chứa `docker/` và `src/`, chạy khối sau trong cùng một cửa sổ Bash. Khi mở cửa sổ mới, chạy lại khối này với đúng tên dự án để kết nối lại volume đã tạo.

```bash
python3 --version
docker context show
docker info --format '{{.ServerVersion}}'
docker compose version
export COMPOSE_PROJECT_NAME=joblocal26210
export TINIX_UID="$(id -u)" TINIX_GID="$(id -g)"
dc() { docker compose -f docker/docker-compose.yml "$@"; }
spark_tool() { dc run --rm --no-deps spark "$@"; }
spark_job() { spark_tool bash src/spark/submit_spark_job.sh "$@"; }
```

### 2. Khởi tạo MongoDB và phân quyền một lần

Chỉ thực hiện trên bản giải nén mới. Tiện ích tạo mật khẩu ngẫu nhiên, khởi động MongoDB 7.0.28, tạo quản trị viên cục bộ, năm vai trò dịch vụ, ba view và các chỉ mục nghiệp vụ. Tiện ích từ chối ghi đè thư mục `.secrets` hoặc volume MongoDB đã tồn tại.

```bash
python3 docker/init_local.py
dc --profile tools config -q
dc ps
```

Chỉ tiếp tục khi thấy `Local MongoDB ready` và MongoDB ở trạng thái `healthy`. Ba mẫu `docker/spark.env.example`, `docker/web.env.example` và `docker/proxy.env.example` mô tả định dạng cấu hình. Tệp sử dụng thật nằm trong `.secrets/`. Hai dịch vụ ETL và Web đăng nhập MongoDB qua `mongo:27017` với `authSource=admin`. Máy chủ truy cập qua `127.0.0.1:27018`. Không sao chép mật khẩu mẫu vào cấu hình, không gửi hoặc đưa `.secrets/` lên Git.

### 3. Khởi động web và đăng nhập

```bash
dc build web
dc run --rm --no-deps -v "$PWD/.secrets:/run/tinix-secrets" web \
  python -m src.ingest.bootstrap_product_users
dc up -d --wait web
curl --retry 10 --retry-all-errors --retry-delay 2 -fsS http://127.0.0.1:8088/api/auth/me
```

Mở [Cổng Việc Làm cục bộ](http://127.0.0.1:8088/). Khi chưa đăng nhập, API trên trả JSON có `"user": null`. Mở riêng `.secrets/ui_accounts.json` để lấy tên đăng nhập và mật khẩu cho `viewer`, `reviewer`, `publisher` hoặc `admin`. Đây là tài khoản web, khác tài khoản dịch vụ trong `accounts.json`. Đăng nhập nhanh trên website công khai dùng môi trường thử riêng. Cấu hình cục bộ mặc định yêu cầu mật khẩu.

Khi chưa nạp dữ liệu, có thể kiểm tra trang chủ và đăng nhập. Tìm kiếm, bộ lọc đại diện, biểu đồ và tra cứu cụm cần các đầu ra tương ứng. Dừng web trước khi tạo dữ liệu.

### 4. Nạp dữ liệu và chạy PySpark

Tải [bản dữ liệu Tinix dùng trong thực nghiệm](https://huggingface.co/datasets/tinixai/vietnamese-job-descriptions/tree/679c3a17347ff6ce769d9bf510c122a087493cf6) về `data/data.parquet`. Gói mã nguồn không chứa dữ liệu này. Nếu SHA-256 sai, dừng và kiểm tra phiên bản. Chạy từng lệnh theo thứ tự, dừng ngay khi có lỗi.

```bash
dc stop web
echo '4d5e11b58490edc40900386986de71e844cd9f0f3a5fc714418747f66462f834  data/data.parquet' | sha256sum -c -
dc --profile tools build spark r
spark_tool python src/ingest/full_ingest.py
spark_tool env PYTHONPATH=/work/src python src/ingest/cohorts.py
spark_job src/spark/layer1.py
spark_job src/spark/benchmark.py 10000
spark_job src/spark/benchmark.py 100000
python3 src/spark/collect_metrics.py --gate
```

Kết quả nạp dự kiến là `INGEST PASS rows=606878 IT=1962`. Chỉ chạy toàn tập khi lệnh `--gate` trả mã 0. Lần chạy Spark đầu cần tải MongoDB Spark Connector 10.7.0. Giữ thư mục `outputs/.ivy2` cho các bước sau.

```bash
spark_job src/spark/benchmark.py 606878
python3 src/spark/collect_metrics.py
spark_tool python -B src/ingest/prepare_diagnostics_and_r_inputs.py
```

### 5. Phân tích R, học máy và hợp nhất

Chạy từ thư mục mã nguồn như trên. Các lệnh tạo kết quả trong `outputs/benchmarks`, `outputs/r_tables` và `outputs/r_figures`. Chỉ dùng cơ sở dữ liệu thực nghiệm riêng vì các tác vụ có thể thay thế kết quả đã tạo.

```bash
dc run --rm --no-deps r Rscript --vanilla src/r/02_cluster_and_dedup_stats.R /work
dc run --rm --no-deps r Rscript --vanilla src/r/03_benchmark_scaling.R /work
sh src/run_perturbation_eval.sh
sh src/run_descriptive_statistics.sh
sh src/run_text_method_evaluation.sh
sh src/run_ml_graph_analysis.sh
```

### 6. Dựng ánh xạ đại diện

Đầu vào là các cặp đã lọc, dữ liệu chuẩn hóa và năm CSV từ mục 5. Khối sau cố định mã nguồn và kết quả của **lần chạy cục bộ** để đối chiếu. Các tệp lịch sử trên máy thực nghiệm không nằm trong gói nộp. Không dùng thư mục phiên cũ hoặc tạo tệp xác nhận giả để bỏ qua bước kiểm tra.

```bash
base=outputs/tinix-legacy-sql-20261225
mkdir "$base" && mkdir "$base"/{published_baseline,reference,sql}
cp src/spark/ml_triage_and_graph_resolution.py "$base/stage3_locked.py"
cp outputs/benchmarks/stage3_{graph_sensitivity,graph_cluster_sizes,before_after_macro,company_profiles,glm_dataset}.csv "$base/published_baseline/"
python3 - "$base" <<'PY'
from pathlib import Path
import hashlib, json, sys
p = Path(sys.argv[1])
files = [p/'stage3_locked.py', *sorted((p/'published_baseline').glob('*.csv'))]
assert len(files) == 6
with (p/'baseline_hashes.json').open('x') as out:
    json.dump({str(f.relative_to(p)): hashlib.sha256(f.read_bytes()).hexdigest() for f in files}, out)
PY
spark_tool bash src/spark/run_canonical_mapping_sql.sh --root "/work/$base" --phase reference
spark_tool bash src/spark/run_canonical_mapping_sql.sh --root "/work/$base" --phase sql
```

Chương trình SQL ghi kết quả tại `sql/verification.json`. Chương trình chính sách lương đọc bản xác nhận ở thư mục gốc của phiên. Chỉ sao chép khi kết quả đối chiếu đạt và số dòng khớp.

```bash
python3 - "$base" <<'PY'
import json, sys
from pathlib import Path
p = Path(sys.argv[1])
data = json.loads((p/'sql/verification.json').read_text())
if data['status'] != 'PASS' or data['rows'] != 606878 or data['distinct_canonicals'] != 478693:
    sys.exit('Dừng vì kết quả đối chiếu không khớp')
with (p/'verification.json').open('x') as out:
    json.dump(data, out)
PY
salary_job() { spark_job src/spark/salary_policy_experiment.py --baseline "/work/$base" --root /work/outputs/tinix-salary-v2-20261225 "$@"; }
salary_job && salary_job --publish
spark_tool python -m src.ingest.build_canonical_serving --activate
```

Kiểm tra `outputs/tinix-salary-v2-20261225/mongo_mapping_verification.json` và `outputs/canonical_serving/current.json` trước khi dùng bộ lọc đại diện. Lệnh công bố ánh xạ từ chối ghi đè phiên đã tồn tại.

### 7. Tạo chỉ mục tìm kiếm và bộ lọc

Khởi động Spark Standalone trên một máy. Hai Worker cùng xử lý chỉ mục chức danh và thống kê BM25. Mỗi lần dựng phải dùng tên thư mục mới.

```bash
cluster() { dc -f docker/docker-compose.standalone.yml --profile standalone "$@"; }
cluster build spark-client
cluster up -d --wait spark-master spark-worker-1 spark-worker-2
run=local01
cluster run --rm --use-aliases spark-client bash src/spark/run_search_mapreduce.sh \
  --bm25 --output "/work/outputs/search_index/runs/$run"
cluster stop spark-worker-1 spark-worker-2 spark-master
spark_tool python -m src.ingest.publish_search_index "outputs/search_index/runs/$run" --activate
spark_tool python -m src.ingest.prepare_job_filter_fields --output "outputs/product_job_filters/runs/$run" --activate
```

Tạo danh sách ngành và năm từ dữ liệu đã nạp, sau đó tổng hợp thông tin thị trường.

```bash
mkdir -p outputs/product
dc run --rm --no-deps -T spark python - <<'PY'
import json, os
from pymongo import MongoClient
with MongoClient(os.environ['MONGO_URI']) as client:
    jobs = client.tinix.jobs_raw
    assert jobs.count_documents({}) == 606878
    filters = {'industries': sorted(i for i in jobs.distinct('job_industry') if i),
               'years': sorted(y for y in jobs.distinct('year') if y is not None)}
with open('outputs/product/job_filters.json', 'x', encoding='utf8') as f:
    json.dump(filters, f, ensure_ascii=False)
PY
spark_tool python -m src.ingest.prepare_user_insights --output "outputs/user_insights/runs/$run" --activate
dc up -d --wait mongo web
```

Mở trang chủ và thử tìm `Java`, bật **Chỉ tin đại diện**, sau đó đăng nhập để kiểm tra `/research`. Ngoài các bảng và biểu đồ đã sinh, một số đối chứng trong báo cáo cần kết quả của đúng lần duyệt hoặc gán nhãn tương ứng. Không dùng số liệu thử để thay thế.

### 8. Bật Redis nếu cần

Web có thể chạy khi không dùng Redis. Để thêm bộ nhớ đệm cục bộ, dùng ảnh Redis đã chỉ định và giữ nguyên ảnh Web ở mục 3. Chỉ thêm biến môi trường một lần.

```bash
dc run --rm --no-deps web python -c 'import redis; print(redis.__version__)'
docker pull redis:7.2.3-bookworm
dc -f docker/docker-compose.redis.yml up -d --wait redis-cache
dc -f docker/docker-compose.redis.yml exec -T redis-cache redis-cli ping
grep -q '^REDIS_URL=' .secrets/web.env || echo 'REDIS_URL=redis://redis-cache:6379/0' >> .secrets/web.env
dc up -d --force-recreate --no-deps web
```

Nếu lệnh đầu báo thiếu thư viện `redis`, dừng và chạy `dc build --no-cache web` bằng `docker/Dockerfile.r` hiện tại rồi thử lại. Redis phải trả `PONG`. Nếu thay bộ dữ liệu, đổi `CACHE_DATA_VERSION` trong `.secrets/web.env` trước khi tạo lại Web.

### 9. Dừng, mở lại và xử lý lỗi

```bash
dc ps
dc logs --tail=40 web
dc -f docker/docker-compose.redis.yml stop web redis-cache mongo
```

Lần mở sau chạy lại khối thiết lập ở mục 1 với cùng tên dự án, sau đó dùng `dc up -d --wait mongo web`. Nếu đã bật Redis, khởi động `redis-cache` theo mục 8 trước khi mở Web. Không chạy lại bước khởi tạo hoặc xử lý toàn tập. Không dùng `down -v` vì sẽ xóa volume MongoDB.

- **Thiếu tệp môi trường** — kiểm tra thư mục hiện tại và ba tệp trong `.secrets/`. Nếu đã có dữ liệu, khôi phục đúng cấu hình của dự án đó.
- **Cổng đang bận** — kiểm tra `docker ps` và dừng dịch vụ xung đột nếu thuộc quyền quản lý của mình.
- **Lỗi quyền ghi** — kiểm tra UID, GID và quyền truy cập `outputs/` của tài khoản chạy Docker.
- **Trang mở được nhưng không có tin** — kiểm tra số bản ghi đã nạp và các tệp `current.json` tại `outputs/search_index`, `outputs/product_job_filters`, `outputs/canonical_serving` và `outputs/user_insights`.

## Chạy Web trên máy ít RAM

Sau khi đã chuẩn bị MongoDB, chỉ mục SQLite và tài khoản dịch vụ, dùng thêm cấu hình sau trong cùng project Compose đang chứa dữ liệu. Giữ nguyên tên dự án Compose và dùng ảnh web đã cài Redis từ mục 8.

```bash
dc -f docker/docker-compose.redis.yml -f docker/docker-compose.small.yml -f - up -d --no-build mongo redis-cache web <<'YAML'
services:
  web:
    image: ${COMPOSE_PROJECT_NAME}-web:latest
YAML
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
