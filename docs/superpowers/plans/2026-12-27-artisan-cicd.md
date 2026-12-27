# CI/CD Artisan Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans. Chủ máy cấm dùng sub agent để viết/sửa: làm
> trực tiếp trong phiên chính. Các bước dùng checkbox (`- [ ]`).

**Goal:** Bản không qua kiểm tra thì không được build; `dev` tự phát hành, `master` chờ duyệt tay.

**Architecture:** Một script kiểm tra Python (`.ci/lvg-check.sh`) dùng chung cho GitHub Actions (PR) và job `test` của
CircleCI. Phần build và phát hành đã có trong `.circleci/config.yml` được giữ, chỉ đổi thứ tự và cổng duyệt.

**Tech Stack:** CircleCI 2.1, GitHub Actions, Python 3.14, pytest, ruff, pylint 4.0.7, Go 1.25.

**Spec:** `docs/superpowers/specs/2026-12-27-artisan-cicd-design.md`

## Global Constraints

- Nhánh làm việc: `lvg/artisan-launcher-auto-update`; đích PR: `dev`.
- Không sửa workflow có sẵn của upstream trong `.github/workflows/`.
- Giữ context `artisan-dev`, `artisan-prod`, tên biến, `versionCode` = số pipeline, `isForceUpdate = false`.
- Chỉ commit, push, mở PR khi chủ repo yêu cầu.
- Không dùng emoji trong mã, tài liệu, thông điệp.

## Review Focus

- Script kiểm tra có bước fail nhưng vẫn thoát 0: phải dừng với mã khác 0 (Task 1, bước 4).
- Context thiếu biến: phải dừng ở job rẻ, trước khi tốn credit Windows (Task 3).
- Test pass trên macOS nhưng fail trên Linux của CI: chạy thử trong container trước (Task 3).
- Merge đồng bộ upstream vào `master` tạo pipeline chờ duyệt: không được tự phát hành (Task 3).
- Chạy lại một pipeline đã phát hành gửi trùng `versionCode`: ERP phải từ chối rõ ràng, không ghi đè (chưa kiểm được từ
  repo này; Task 4 ghi vào tài liệu).

---

### Task 1: Script kiểm tra và dọn lint của `src/erp`

**Files:**
- Create: `.ci/lvg-check.sh`
- Modify: `src/erp/background.py:150`, `src/erp/numfmt.py:68`, `src/erp/roast_flow.py:488`, `src/erp/config.py:150`,
  `src/erp/session.py:169`

**Interfaces:**
- Produces: `.ci/lvg-check.sh` — không tham số, chạy được từ thư mục bất kỳ, thoát khác 0 khi có bước fail. Không cài
  gói; môi trường gọi phải cài `src/requirements.txt` và `src/requirements-dev.txt` trước.

- [ ] **Step 1:** Viết script: `set -euo pipefail`, `cd` vào `src` theo vị trí của script,
  `export QT_QPA_PLATFORM=offscreen`, lần lượt:
  - `ruff check erp`
  - `pylint --disable=C,R,E0401,E0611 --extension-pkg-allow-list=PyQt6 --load-plugins=pylint.extensions.no_self_use,pylint.extensions.private_import erp`
  - `python -m pytest test/unitary/erp -q`
- [ ] **Step 2:** Run `bash .ci/lvg-check.sh`. Expected: FAIL ở ruff với `RSE102`, `SIM103`, `PLW0108`.
- [ ] **Step 3:** Sửa 3 lỗi ruff và cảnh báo pylint, không đổi hành vi. `config.py`: đổi tên biến cục bộ `environment`
  thành `env_name`. `session.py`: giữ tên tham số `json` (nơi gọi dùng keyword), thêm
  `# pylint: disable=redefined-outer-name` trên dòng đó.
- [ ] **Step 4:** Run `bash .ci/lvg-check.sh`; expected: thoát 0. Tạm thêm một test `assert False` trong
  `test/unitary/erp`, chạy lại; expected: mã thoát khác 0. Xóa test tạm.

### Task 2: Test chập chờn `test_gives_the_roaster_back_once`

**Files:**
- Modify: `src/erp/gate.py` hoặc `src/test/unitary/erp/test_erp_gate.py` (theo nguyên nhân tìm được)

**Interfaces:** không có.

Đã biết: lỗi là `RuntimeError: wrapped C/C++ object of type _Bridge has been deleted` tại `gate.py:444`, gặp 1/4 lần
chạy cả thư mục `test/unitary/erp`; chạy riêng file thì pass. Nguyên nhân chưa rõ.

- [ ] **Step 1:** Dùng superpowers:systematic-debugging. Tái hiện:
  `for i in $(seq 30); do python3 -m pytest test/unitary/erp -q -x -p no:cacheprovider || break; done` (trong `src`,
  `QT_QPA_PLATFORM=offscreen`).
- [ ] **Step 2:** Xác định ai hủy đối tượng Qt của `_Bridge`; viết một test fail ổn định cho đúng nguyên nhân đó.
- [ ] **Step 3:** Sửa tại nguyên nhân. Không dùng retry, không skip test.
- [ ] **Step 4:** Chạy lại vòng lặp ở Step 1; expected: 30/30 pass. Nếu không tái hiện được sau 60 lần: không sửa mò,
  báo chủ repo.

### Task 3: CircleCI và GitHub Actions

**Files:**
- Modify: `.circleci/config.yml`
- Create: `.github/workflows/lvg-quality.yml`

**Interfaces:**
- Consumes: `.ci/lvg-check.sh` (Task 1).

- [ ] **Step 1:** Trong `config.yml`, thêm job `test`: image `cimg/python:3.14`, cài thư viện hệ thống Qt
  (`libegl1 libgl1 libxkbcommon0 libfontconfig1 libdbus-1-3`), cài `src/requirements-dev.txt` rồi
  `src/requirements.txt`, chạy `bash .ci/lvg-check.sh`.
- [ ] **Step 2:** Job `launcher` nhận context của môi trường và gọi `validate_env` với
  `ERP_API_BASE_URL ERP_ENVIRONMENT APP_VERSIONS_URL APP_VERSIONS_TOKEN` trước bước build.
- [ ] **Step 3:** Đổi workflow (mọi job giữ filter nhánh):
  - `dev`: `test_dev` -> `launcher_dev` -> `windows_build_dev` -> `publish_dev`; xóa `approve_dev`.
  - `prod`: `test_prod` -> `approve_prod` -> `launcher_prod` -> `windows_build_prod` -> `publish_prod`.
  - Sửa khối comment đầu file cho khớp.
- [ ] **Step 4:** Viết `lvg-quality.yml`: `on.pull_request.branches: [dev, master]`, `permissions: contents: read`,
  `ubuntu-latest`, Python 3.14 (cache pip), Go 1.25; cùng thư viện hệ thống và lệnh cài như Step 1; chạy
  `bash .ci/lvg-check.sh` và `cd launcher && go vet ./... && GOOS=windows go vet ./... && go test ./...`.
- [ ] **Step 5:** Kiểm cấu hình: `circleci config validate` nếu máy có CLI; nếu không, parse YAML hai file bằng Python.
  Đọc lại đồ thị: trong `prod` không có đường nào tới `publish_prod` mà không qua `approve_prod`.
- [ ] **Step 6:** Chạy job `test` như trên CI, bằng context docker đang có (không đổi):
  `docker run --rm -v "$PWD":/repo:ro python:3.14-slim bash -c '<chép /repo ra /tmp, cài thư viện và gói, chạy lvg-check.sh>'`.
  Expected: thoát 0. Container tự xóa nhờ `--rm`. Fail do khác biệt Linux thì sửa trong task này.

### Task 4: Tài liệu phát hành

**Files:**
- Modify: `docs/auto-update.md` (mục 3)

**Interfaces:** không có.

- [ ] **Step 1:** Cập nhật mục 3: luồng của spec, nội dung cổng chặn và phần không chặn, việc chủ repo phải làm (nối
  repo, hai context, R2 và `APP_VERSIONS_TOKEN` trên ERP, làm trước khi merge vào `dev`), và lưu ý không chạy lại
  pipeline đã phát hành.
- [ ] **Step 2:** `grep -n "approve_dev\|bấm \*\*approve\*\*" docs/auto-update.md .circleci/config.yml`; expected: không
  còn chỗ nào nói `dev` cần duyệt.
- [ ] **Step 3:** Chạy `bash .ci/lvg-check.sh` và test launcher lần cuối, báo kết quả, hỏi chủ repo về commit và PR.

## Ngoài kế hoạch (kiểm sau khi merge, cần chủ repo)

Ba điều kiện "coi là xong" của spec (PR đỏ khi test fail, bản hiện trên ERP dev, máy Windows tự cập nhật) chỉ kiểm được
khi CircleCI đã nối và có máy Windows thật.
