# CI/CD cho Artisan (LVG ERP fork) — thiết kế

## Mục đích

Artisan có launcher tự cập nhật: bản được phát hành lên ERP sẽ tự xuống máy rang. Vì vậy bản không qua kiểm tra thì
không được build, và bản production chỉ lên khi chủ repo duyệt.

## Luồng

```text
PR vào dev / master   GitHub Actions: kiểm tra
push dev              CircleCI: kiểm tra -> launcher -> build Windows -> phát hành ERP dev (tự động)
push master           CircleCI: kiểm tra -> [duyệt tay] -> launcher -> build Windows -> phát hành ERP production
```

Bước duyệt đặt trước khi build, như cấu hình hiện tại và như `lvg-erp-mobile`: không duyệt thì không tốn credit
Windows.

## Cách làm đã cân nhắc

| Cách | Đánh đổi |
|---|---|
| Gom hết sang GitHub Actions | Build Windows miễn phí (repo public), nhưng lệch với phần còn lại của LVG |
| Giữ CircleCI (đã chọn) | Tốn credit Windows; đồng bộ với `lvg-erp`, `lvg-erp-mobile` và dùng lại pipeline đã viết |

Chủ repo chọn CircleCI.

## Nội dung kiểm tra (chặn)

Dùng chung cho GitHub Actions và job `test` của CircleCI, viết trong một script ở `.ci/`:

- Test launcher: `go vet` (cả `GOOS=windows`), `go test`.
- Test ERP: `pytest test/unitary/erp`.
- `ruff check` và `pylint` cho `src/erp`.

Không chặn: toàn bộ test và mypy của upstream. Đo ngày 27/12/2026 trên máy dev: 23 fail, 10 error, mypy 353 lỗi; một
phần do máy thiếu gói dev. Fork chỉ sửa ít mã upstream, đưa chúng vào cổng chặn lúc này sẽ làm không phát hành được.
Rủi ro chấp nhận: lỗi do phần sửa trong `src/artisanlib` gây ra cho test upstream sẽ không bị chặn.

## Thay đổi

| File | Việc |
|---|---|
| `.circleci/config.yml` | Thêm job `test` (Linux) chạy trước; bỏ `approve_dev`; giữ `approve_prod` |
| `.github/workflows/lvg-quality.yml` | Mới; chạy khi mở PR vào `dev`, `master`. Không sửa workflow của upstream |
| `.ci/` | Script kiểm tra dùng chung |
| `src/erp/`, `src/test/unitary/erp/` | Sửa test chập chờn `test_gives_the_roaster_back_once` và 3 cảnh báo pylint |
| `docs/auto-update.md` | Mục Phát hành |

Giữ nguyên: context `artisan-dev`, `artisan-prod` và tên biến; `versionCode` = số pipeline; `isForceUpdate = false`
khi upload, admin bật trên ERP.

Làm trên nhánh `lvg/artisan-launcher-auto-update`, mở PR vào `dev`.

## Chủ repo cần làm (không làm được từ mã nguồn)

1. Nối repo `artisan-roaster` vào CircleCI.
2. Tạo context `artisan-dev`, `artisan-prod` với biến ghi ở `docs/auto-update.md`.
3. ERP dev và production: cấu hình R2 phát hành và `APP_VERSIONS_TOKEN`; CircleCI gọi tới được.

Làm xong trước khi merge PR vào `dev`, vì merge sẽ tự phát hành.

## Coi là xong khi

- PR vào `dev` chạy kiểm tra và đỏ nếu một test ERP fail.
- Merge vào `dev` cho ra một bản trên màn Phiên bản ứng dụng của ERP dev.
- Một máy Windows cài bản đó rồi tự cập nhật được lên bản kế tiếp.

`master` hiện chưa có mã ERP; phát hành production lần đầu là một bước riêng (merge `dev` vào `master`), ngoài phạm vi
này.
